"""命令行入口。

五个子命令，各自对应法源里的一条落地动作：

============  ==========================================  ==================
命令          作用                                        法源
============  ==========================================  ==================
``check``     变更准入判定（R1–R4）                       §6
``audit``     全库覆盖率报表 + 门槛判定                    §9.3
``new``       从模板生成一份可提交的意图文档               §3.3
``snapshot``  导出公开面 token（契约初稿）                 §5
``template``  打印模板 / 评审清单                          §3.3
============  ==========================================  ==================
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

# 源文件直跑（无包上下文）时先注入 src，再走绝对导入；
# 作为包导入（python -m nova_idd / console script）时不改 sys.path。
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nova_idd import astscan, templates  # noqa: E402
from nova_idd.__about__ import __title__, __version__  # noqa: E402
from nova_idd.changeset import Changeset, Git  # noqa: E402
from nova_idd.errors import NovaIddConfigError, NovaIddError  # noqa: E402
from nova_idd.gate import DEFAULT_INTENTS_DIR, Gate  # noqa: E402
from nova_idd.intent import Intent, check_identity, check_missing_sections  # noqa: E402
from nova_idd.report import Report  # noqa: E402

PROG = "nova-idd"


# --------------------------------------------------------------------------
# 输出
# --------------------------------------------------------------------------
def _print_report(report: Report, as_json: bool, command: str, root: Path) -> None:
    if as_json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return
    print(f"{PROG} {__version__} · {command} · root={root}")
    changed = report.changed
    if changed:
        print(
            f"变更：代码 {len(changed.get('code', []))} 个"
            f" · 意图 {len(changed.get('intent', []))} 个"
        )
    for issue in report.issues:
        flag = "E" if issue.is_error else "W"
        print(f"  [{flag}] {issue.rule:<7} {issue.path}: {issue.message}")
    stats = report.stats
    if stats:
        print(
            f"统计：意图 {stats.get('intents', 0)}（final {stats.get('final', 0)}）"
            f" · 覆盖 {float(stats.get('covered', 0.0)):.1%}"
            f"（{stats.get('covered_files', 0)}/{stats.get('code_files', 0)}）"
        )
    errors, warnings = len(report.errors), len(report.warnings)
    verdict = "FATAL" if report.fatal else ("PASS" if not errors else "FAIL")
    print(f"结果：{verdict}（{errors} 拦截 / {warnings} 警告）")


# --------------------------------------------------------------------------
# check
# --------------------------------------------------------------------------
def cmd_check(args: argparse.Namespace) -> int:
    root = Path(args.root)
    git = Git(root)
    gate = Gate(root=root, git=git, today=date.today())
    if args.allow_any_signer:
        gate.config.allow_any_signer = True
    if args.paths:
        changeset = Changeset.from_pairs([("M", p.replace("\\", "/")) for p in args.paths])
    elif args.staged:
        changeset = Changeset.from_git(git, staged=True)
    else:
        changeset = Changeset.from_git(git, range_=args.range or "HEAD")
    report = gate.run(changeset)
    _print_report(report, args.json, "check", gate.root)
    return report.exit_code


# --------------------------------------------------------------------------
# audit
# --------------------------------------------------------------------------
def cmd_audit(args: argparse.Namespace) -> int:
    root = Path(args.root)
    gate = Gate(root=root, today=date.today())
    if args.fail_under is not None:
        gate.config.fail_under = args.fail_under
    report = gate.audit()
    if not args.json:
        _print_report(report, False, "audit", gate.root)
        top = report.stats.get("uncovered_top") or []
        if top:
            print(f"未覆盖 top {len(top)}（按体积排序，先啃硬骨头）：")
            for rel in top:
                size = (gate.root / rel).stat().st_size
                print(f"  {size:>8}  {rel}")
        elif report.stats.get("code_files"):
            print("未覆盖：无（全覆盖）")
        return report.exit_code
    _print_report(report, True, "audit", gate.root)
    return report.exit_code


# --------------------------------------------------------------------------
# new
# --------------------------------------------------------------------------
def cmd_new(args: argparse.Namespace) -> int:
    covers = tuple(args.covers or ())
    owner = args.owner.strip()
    if not owner:
        email = Git(args.root).user_email() if Git(args.root).available else ""
        owner = f"{email}" if email else "unknown <unknown@example.com>"
    text = templates.render(
        args.level,
        intent_id=args.id,
        title=args.title,
        owner=owner,
        covers=covers,
        today=date.today(),
    )
    target = templates.default_path(args.root, args.intents_dir, args.id)
    rel = target.relative_to(Path(args.root).resolve()) if target.is_absolute() else target
    intent = Intent.from_text(text, rel.as_posix())
    issues = check_identity(intent) + check_missing_sections(intent)
    blockers = [i for i in issues if i.is_error]
    if blockers:
        for issue in blockers:
            print(f"模板自检失败 [{issue.rule}] {issue.message}", file=sys.stderr)
        return 2
    if args.write:
        if target.exists():
            print(f"nova-idd: {target} 已存在，拒绝覆盖（意图文件不可静默改写）", file=sys.stderr)
            return 2
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
        print(f"已写入 {target}")
        return 0
    print(text)
    return 0


# --------------------------------------------------------------------------
# snapshot
# --------------------------------------------------------------------------
_IDENT_RE = re.compile(r"^[A-Za-z_]\w*$")


def _api_tokens(api_file: Path, type_filter: str | None, exclude: set[str]) -> tuple[list[str], list[str]]:
    data = json.loads(api_file.read_text(encoding="utf-8"))
    types = data.get("types") or {}
    if not isinstance(types, dict):
        raise NovaIddConfigError(f"{api_file}: 缺少 types 映射（schema 不符）")
    tokens: list[str] = []
    skipped: list[str] = []
    for full_name, spec in types.items():
        short = full_name.rsplit(".", 1)[-1]
        if type_filter and short != type_filter:
            continue
        for prop in spec.get("props", []):
            raw = prop[3:] if prop.startswith("ro ") else prop
            name, _, typ = raw.rpartition(":")
            name = name.strip()
            if name in exclude:
                continue
            if not _IDENT_RE.match(name):
                # 冻结文件自身可能把委托作用域属性写进来（已知缺陷），跳过并报告
                skipped.append(f"{short}.{name or prop}")
                continue
            tokens.append(f"qmlproperty {short}.{name} -> *")
        for sig in spec.get("signals", []):
            name, _, args_raw = sig.partition("(")
            name = name.strip()
            if name in exclude or not _IDENT_RE.match(name):
                continue
            tokens.append(f"qmlsignal {short}.{name}({args_raw.rstrip(')').strip()})")
        for method in spec.get("methods", []):
            name, _, args_raw = method.partition("(")
            name = name.strip()
            if name in exclude or not _IDENT_RE.match(name):
                continue
            tokens.append(f"qmlfunction {short}.{name}({args_raw.rstrip(')').strip()})")
    return sorted(set(tokens)), sorted(set(skipped))


def cmd_snapshot(args: argparse.Namespace) -> int:
    exclude = {x.strip() for x in (args.exclude or "").split(",") if x.strip()}
    if args.from_api_json:
        tokens, skipped = _api_tokens(Path(args.from_api_json), args.filter, exclude)
        for name in skipped:
            print(f"nova-idd: 跳过非法成员名 {name!r}（冻结文件疑似含委托作用域属性）", file=sys.stderr)
    else:
        if not args.path:
            raise NovaIddConfigError("snapshot 需要 <path> 或 --from-api-json")
        tokens = []
        for item in args.path:
            tokens.extend(astscan.surface_of_file(Path(item)))
        tokens = sorted(set(tokens))
    if args.json:
        print(json.dumps({"tokens": tokens}, ensure_ascii=False, indent=2))
    else:
        for token in tokens:
            print(token)
    return 0


# --------------------------------------------------------------------------
# template
# --------------------------------------------------------------------------
def cmd_template(args: argparse.Namespace) -> int:
    if args.checklist:
        print(templates.checklist(), end="")
        return 0
    if not args.level:
        raise NovaIddConfigError("template 需要 --level L1..L5 或 --checklist")
    print(templates.load_template(args.level), end="")
    return 0


# --------------------------------------------------------------------------
# argparse
# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="意图驱动开发（IDD）门禁 —— 无意图，不代码。",
        epilog="法源：docs/IDD_ENTERPRISE.md",
    )
    parser.add_argument("--version", action="version", version=f"{__title__} {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", help="变更准入判定（R1–R4）")
    p.add_argument("--root", default=".", help="仓库根（默认当前目录）")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--staged", action="store_true", help="只看暂存区（pre-commit）")
    group.add_argument("--range", default=None, help="两点区间，如 origin/main...HEAD（CI 权威）")
    p.add_argument("--paths", nargs="*", help="直接指定变更文件（退化模式：不判 R1b/R2b）")
    p.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    p.add_argument("--allow-any-signer", action="store_true", help="不校验签署人身份")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("audit", help="全库覆盖率审计")
    p.add_argument("--root", default=".")
    p.add_argument("--json", action="store_true")
    p.add_argument("--fail-under", type=float, default=None, help="覆盖率门槛，如 0.8")
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("new", help="从模板生成意图文档")
    p.add_argument("--level", required=True, choices=list(templates.LEVEL_FILES))
    p.add_argument("--id", required=True, help="INT-L2-模块-001")
    p.add_argument("--title", required=True)
    p.add_argument("--owner", default="", help="name <email>；缺省取 git user.email")
    p.add_argument("--covers", nargs="*", default=None, help="covers glob（L5 不接受）")
    p.add_argument("--root", default=".")
    p.add_argument("--intents-dir", default=DEFAULT_INTENTS_DIR)
    p.add_argument("--write", action="store_true", help="写入 docs/intent/<ID>.md")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("snapshot", help="导出公开面 token")
    p.add_argument("path", nargs="*", help="源码文件（.py/.qml/.js/.ts）")
    p.add_argument("--from-api-json", default=None, help="从 API 冻结文件派生（类型记为 *）")
    p.add_argument("--filter", default=None, help="只取某个类型，如 NovaSegmented")
    p.add_argument("--exclude", default=None, help="逗号分隔的成员名，剔除已知污染")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_snapshot)

    p = sub.add_parser("template", help="打印模板 / 评审清单")
    p.add_argument("--level", choices=list(templates.LEVEL_FILES), default=None)
    p.add_argument("--checklist", action="store_true")
    p.set_defaults(func=cmd_template)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except NovaIddError as exc:
        print(f"{PROG}: {exc}", file=sys.stderr)
        return 2


__all__ = ["build_parser", "main"]

if __name__ == "__main__":
    sys.exit(main())
