"""门禁：R1–R4 四条规则 + 覆盖率审计。

规则编号与判据见 docs/IDD_ENTERPRISE.md §6。这里只做一件事 ——
把「意图」这个本来是散文的东西，变成一组**集合运算 + 文件存在性 + 行号区间**
判定。凡是不能落到这三样上的，本模块一律不判（见 §6.2）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import astscan
from .changeset import Changeset, Git
from .errors import NovaIddConfigError
from .globs import match_any
from .intent import (
    FINAL,
    Intent,
    check_final,
    check_identity,
    check_missing_sections,
    check_supersede,
    split_document,
)
from .report import Report

DEFAULT_INTENTS_DIR = "docs/intent"
CONFIG_NAME = ".nova-idd.toml"
LEGACY_NAME = "_legacy.yaml"

_SKIP_DIRS = {
    ".git",
    ".hg",
    ".idea",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "htmlcov",
    "node_modules",
    "venv",
}

_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

#: 工程上「不算代码」的后缀（意图文档、配置、壳脚本都不该被 R1 追着要意图）。
_NON_CODE_SUFFIX = frozenset({".md", ".txt", ".toml", ".json", ".yaml", ".yml", ".cfg", ".ini"})


# --------------------------------------------------------------------------
# 配置
# --------------------------------------------------------------------------
@dataclass
class LegacyConfig:
    """``_legacy.yaml``：未收编路径的白名单。只减不增，且必须有期限。"""

    paths: tuple[str, ...] = ()
    deadline: date | None = None

    def active(self, today: date) -> bool:
        return self.deadline is None or today <= self.deadline

    def matches(self, path: str, today: date) -> bool:
        return self.active(today) and match_any(self.paths, path)


@dataclass
class GateConfig:
    intents_dir: str = DEFAULT_INTENTS_DIR
    exempt: tuple[str, ...] = astscan.DEFAULT_EXEMPT_PREFIXES
    allow_any_signer: bool = False
    fail_under: float = 0.0


def load_legacy(path: Path) -> LegacyConfig:
    """解析受限格式的 ``_legacy.yaml``（只认 ``paths:`` 列表与 ``deadline:``）。"""
    if not path.is_file():
        return LegacyConfig()
    paths: list[str] = []
    deadline: date | None = None
    in_paths = False
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if in_paths and line.startswith("- "):
            paths.append(line[2:].strip().strip("\"'"))
            continue
        m = re.match(r"^([A-Za-z_]+):(.*)$", line)
        if not m:
            raise NovaIddConfigError(f"{path.name} 第 {lineno} 行无法解析：{raw!r}")
        key, rest = m.group(1), m.group(2).strip().strip("\"'")
        if key == "paths":
            in_paths = True
            if rest:
                raise NovaIddConfigError(f"{path.name}: paths 必须用「paths:」+「- glob」列表写法")
        elif key == "deadline":
            in_paths = False
            try:
                deadline = date.fromisoformat(rest)
            except ValueError as exc:
                raise NovaIddConfigError(f"{path.name}: deadline 必须是 YYYY-MM-DD，得到 {rest!r}") from exc
        else:
            raise NovaIddConfigError(f"{path.name}: 未知键 {key!r}（只支持 paths / deadline）")
    return LegacyConfig(tuple(paths), deadline)


def load_config(root: Path) -> GateConfig:
    """读 ``.nova-idd.toml``（可选）。禁止把源码根放进豁免 —— 那是关掉门禁。"""
    cfg_path = root / CONFIG_NAME
    cfg = GateConfig()
    if not cfg_path.is_file():
        return cfg
    try:
        import tomllib
    except ModuleNotFoundError as exc:  # pragma: no cover - 3.10 及以下
        raise NovaIddConfigError("读取 .nova-idd.toml 需要 Python 3.11+（标准库 tomllib）") from exc
    data = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
    intent = data.get("intent", {})
    code = data.get("code", {})
    gate = data.get("gate", {})
    cfg.intents_dir = str(intent.get("dir", cfg.intents_dir)).rstrip("/")
    if "exempt" in code:
        cfg.exempt = tuple(str(x) for x in code["exempt"])
    cfg.allow_any_signer = bool(gate.get("allow_any_signer", cfg.allow_any_signer))
    cfg.fail_under = float(gate.get("fail_under", cfg.fail_under))
    for bad in ("", "/", "./", "src/", "src"):
        if bad in cfg.exempt:
            raise NovaIddConfigError(f"豁免目录不允许包含 {bad!r}（等于关掉门禁）")
    return cfg


# --------------------------------------------------------------------------
# 门禁
# --------------------------------------------------------------------------
@dataclass
class Gate:
    """一次仓库级判定。"""

    root: Path | str = "."
    config: GateConfig | None = None
    git: Git | None = None
    today: date | None = None

    def __post_init__(self) -> None:
        self.root = Path(self.root).resolve()
        self.config = self.config or load_config(self.root)
        self.git = self.git if self.git is not None else Git(self.root)
        self.today = self.today or date.today()
        self.legacy = load_legacy(self.root / self.config.intents_dir / LEGACY_NAME)
        self._intents: dict[str, Intent] = {}
        self._files: list[str] | None = None

    # -- 基础设施 ---------------------------------------------------------
    @property
    def intents_dir(self) -> Path:
        return self.root / self.config.intents_dir

    def _iter_files(self) -> list[str]:
        if self._files is None:
            out: list[str] = []
            for path in self.root.rglob("*"):
                if not path.is_file():
                    continue
                parts = path.relative_to(self.root).parts
                if any(p in _SKIP_DIRS for p in parts[:-1]):
                    continue
                out.append(path.relative_to(self.root).as_posix())
            self._files = sorted(out)
        return self._files

    def _load_intents(self, report: Report) -> None:
        if not self.intents_dir.is_dir():
            raise NovaIddConfigError(f"意图目录不存在：{self.config.intents_dir}")
        seen: dict[str, str] = {}
        for path in sorted(self.intents_dir.rglob("INT-*.md")):
            try:
                intent = Intent.parse(path, root=self.root)
            except Exception as exc:  # noqa: BLE001 - 解析失败一律 fatal
                report.fatal = True
                report.error("R4-parse", "PARSE", path.relative_to(self.root).as_posix(), str(exc))
                continue
            if intent.id in seen:
                report.error(
                    "R4a",
                    "ID-DUP",
                    intent.path,
                    f"ID {intent.id} 重复出现（另一处 {seen[intent.id]}）",
                )
            seen[intent.id] = intent.path
            self._intents[intent.id] = intent

    def _check_structure(self, report: Report) -> None:
        ids = set(self._intents)
        files = self._iter_files()
        for intent in self._intents.values():
            for issue in check_identity(intent) + check_final(intent) + check_missing_sections(intent):
                report.add(issue)
            if intent.is_final:
                for issue in check_supersede(intent, ids, self._intents):
                    report.add(issue)
            if intent.is_final:
                for pattern in intent.covers:
                    if not any(match_any((pattern,), f) for f in files):
                        report.error(
                            "R4b",
                            "DANGLING-COVERS",
                            intent.path,
                            f"covers 的 {pattern!r} 命中不到任何真实文件（悬空声明）",
                        )
            if intent.is_final and not self.config.allow_any_signer:
                self._check_signature(intent, report)

    def _check_signature(self, intent: Intent, report: Report) -> None:
        """R2a 附则（法源 §8）：签署人身份 + 签署指向的 commit 必须真的做过这件事。

        ``signoff.commit`` 的判据是「该 commit 触及本意图文件，**或触及 covers 内的文件**」。
        为什么允许后者：首次封版时意图往往与代码同一次提交，要求「指向一个含最终版意图
        文件的 commit」在数学上不可能（那个 commit 的 sha 还没产生）。而一次真实改动
        过的代码提交，同样能证明「签名的人当时确实在做这件事」。
        """
        by = str(intent.signoff.get("by", "")).strip()
        if by:
            email = self.git.user_email() if self.git.available else ""
            owners = self._codeowners()
            if not (email and by == email) and by not in owners:
                report.warn(
                    "W4",
                    "SIGNER",
                    intent.path,
                    f"signoff.by={by!r} 既不等于本机 git email（{email or '未知'}）也不在 CODEOWNERS",
                )
        self._check_signed_commit(intent, report)

    def _check_signed_commit(self, intent: Intent, report: Report) -> None:
        sha = str(intent.signoff.get("commit", "")).strip()
        if not sha:
            return
        if not (self.git.available and self.git.has_head()):
            report.warn("W6", "SIGNOFF-NOGIT", intent.path, "无 git 历史，无法校验 signoff.commit")
            return
        if not self.git.commit_exists(sha):
            report.warn(
                "W6",
                "SIGNOFF-PENDING",
                intent.path,
                f"signoff.commit {sha!r} 尚不存在（首次封版常见，提交后复跑应转绿）",
            )
            return
        touched = self.git.commit_files(sha)
        if intent.path in touched:
            return
        if any(match_any(intent.covers, f) for f in touched):
            return
        report.error(
            "R2a",
            "SIGNOFF-COMMIT",
            intent.path,
            f"signoff.commit {sha[:8]} 既没碰本意图文件，也没碰 covers 内任何文件 —— 等于没签",
        )

    def _codeowners(self) -> set[str]:
        path = self.root / "CODEOWNERS"
        if not path.is_file():
            return set()
        out: set[str] = set()
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            for token in line.split()[1:]:
                out.add(token.lstrip("@"))
                out.add(token)
        return out

    # -- R1 覆盖 ----------------------------------------------------------
    def _covering(self, path: str) -> list[Intent]:
        return [
            i for i in self._intents.values() if i.is_final and match_any(i.covers, path)
        ]

    def _check_coverage(self, report: Report, changeset: Changeset) -> None:
        changed_intents = {c.path for c in changeset.intents(self.config.intents_dir)}
        for change in changeset.code(self.config.exempt):
            covering = self._covering(change.path)
            if not covering:
                if self.legacy.matches(change.path, self.today):
                    report.warn(
                        "W1",
                        "LEGACY-SKIP",
                        change.path,
                        "命中 _legacy.yaml 白名单，暂不拦截（到期后自动转拦截）",
                    )
                else:
                    report.error(
                        "R1a",
                        "UNCOVERED",
                        change.path,
                        "没有任何 final 意图覆盖此文件（无意图，不代码）",
                    )
                continue
            touched = any(i.path in changed_intents for i in covering)
            if change.is_new and not touched:
                report.error(
                    "R1b",
                    "NEW-NEEDS-INTENT",
                    change.path,
                    "新增文件，但覆盖它的意图不在本次变更集里（"
                    + ", ".join(i.id for i in covering)
                    + "）",
                )
            elif not touched:
                report.warn(
                    "W2",
                    "INTENT-UNTOUCHED",
                    change.path,
                    "覆盖它的 final 意图未随本次改动更新（契约未变可忽略）",
                )

    # -- R2b 封版不可静默改 -----------------------------------------------
    def _check_frozen_edits(self, report: Report, changeset: Changeset) -> None:
        if not (self.git.available and self.git.has_head()):
            return
        for change in changeset.intents(self.config.intents_dir):
            if change.is_new:
                continue
            head_text = self.git.show("HEAD", change.path)
            if not head_text:
                continue
            try:
                meta, _ = split_document(head_text, change.path)
            except Exception:  # noqa: BLE001 - HEAD 版本坏了，交给 R4-parse
                continue
            if str(meta.get("status", "")) != FINAL:
                continue
            self._assert_only_changelog(report, change.path)

    def _assert_only_changelog(self, report: Report, path: str) -> None:
        try:
            text = (self.root / path).read_text(encoding="utf-8-sig")
            diff = self.git.diff_u0("HEAD", path)
        except OSError as exc:  # pragma: no cover
            report.error("R2b", "READ-FAIL", path, str(exc))
            return
        allowed = _allowed_lines(text)
        lines = text.splitlines()
        bad = [n for n in _added_line_numbers(diff) if n not in allowed and lines[n - 1].strip()]
        if not bad:
            return
        report.error(
            "R2b",
            "SILENT-EDIT",
            path,
            f"final 意图被改动，{len(bad)} 行落在「## 变更记录」之外（首次第 {bad[0]} 行："
            f"{lines[bad[0] - 1].strip()[:60]!r}）—— 封版文档只允许追加变更记录",
        )

    # -- R3 契约 ----------------------------------------------------------
    def _check_contracts(self, report: Report, changeset: Changeset) -> None:
        by_intent: dict[str, list[str]] = {}
        for change in changeset.code(self.config.exempt):
            for intent in self._covering(change.path):
                if intent.contract is None:
                    continue
                by_intent.setdefault(intent.id, []).append(change.path)
        for intent_id, paths in sorted(by_intent.items()):
            intent = self._intents[intent_id]
            surface: set[str] = set()
            scanned = 0
            for rel in sorted(set(paths)):
                target = self.root / rel
                if not target.is_file():
                    continue
                try:
                    surface.update(astscan.surface_of_file(target))
                except Exception as exc:  # noqa: BLE001
                    report.fatal = True
                    report.error("R3", "SCAN-FAIL", rel, str(exc))
                    continue
                scanned += 1
            if not scanned:
                continue
            declared = set(intent.contract or ())
            removed_ok = set(intent.contract_removed)
            added = sorted(surface - declared - removed_ok)
            gone = sorted(declared - surface - removed_ok)
            stale = sorted(removed_ok & surface)
            if added:
                report.error(
                    "R3a",
                    "CONTRACT-ADDED",
                    intent.path,
                    f"{intent_id} 的公开面新增未进契约：{_join(added)}",
                )
            if gone:
                report.error(
                    "R3b",
                    "CONTRACT-REMOVED",
                    intent.path,
                    f"{intent_id} 的契约项已从代码消失且未在 contract_removed 声明：{_join(gone)}",
                )
            if stale:
                report.warn(
                    "W5",
                    "CONTRACT-STALE",
                    intent.path,
                    f"contract_removed 声明移除但代码里仍在：{_join(stale)}",
                )

    # -- 统计 -------------------------------------------------------------
    def _coverage_stats(self) -> dict[str, object]:
        finals = [i for i in self._intents.values() if i.is_final and i.covers]
        code = [
            f
            for f in self._iter_files()
            if Path(f).suffix.lower() in astscan.CODE_SUFFIXES
            and not any(f.startswith(p) for p in self.config.exempt)
            and Path(f).suffix.lower() not in _NON_CODE_SUFFIX
        ]
        covered = [f for f in code if any(match_any(i.covers, f) for i in finals)]
        ratio = round(len(covered) / len(code), 4) if code else 1.0
        return {
            "intents": len(self._intents),
            "final": sum(1 for i in self._intents.values() if i.is_final),
            "code_files": len(code),
            "covered_files": len(covered),
            "covered": ratio,
        }

    # -- 对外 -------------------------------------------------------------
    def run(self, changeset: Changeset) -> Report:
        report = Report(
            root=str(self.root),
            changed={
                "code": [c.path for c in changeset.code(self.config.exempt)],
                "intent": [c.path for c in changeset.intents(self.config.intents_dir)],
            },
        )
        self._load_intents(report)
        self._check_structure(report)
        self._check_frozen_edits(report, changeset)
        self._check_coverage(report, changeset)
        self._check_contracts(report, changeset)
        report.stats = self._coverage_stats()
        return report

    def audit(self) -> Report:
        """全库覆盖率审计（不看变更集）。"""
        report = Report(root=str(self.root))
        self._load_intents(report)
        self._check_structure(report)
        stats = self._coverage_stats()
        report.stats = stats
        finals = [i for i in self._intents.values() if i.is_final and i.covers]
        code = [
            f
            for f in self._iter_files()
            if Path(f).suffix.lower() in astscan.CODE_SUFFIXES
            and not any(f.startswith(p) for p in self.config.exempt)
        ]
        uncovered = [f for f in code if not any(match_any(i.covers, f) for i in finals)]
        uncovered.sort(key=lambda f: (self.root / f).stat().st_size, reverse=True)
        report.stats["uncovered_top"] = uncovered[:20]
        if self.config.fail_under and float(stats["covered"]) < self.config.fail_under:
            report.error(
                "R-AUDIT",
                "COVERAGE-LOW",
                self.config.intents_dir,
                f"覆盖率 {stats['covered']:.1%} 低于门槛 {self.config.fail_under:.1%}",
            )
        return report


def _join(tokens: list[str], limit: int = 6) -> str:
    head = ", ".join(tokens[:limit])
    return head if len(tokens) <= limit else f"{head} … 共 {len(tokens)} 项"


def _allowed_lines(text: str) -> set[int]:
    """允许被改的行号：front-matter 区 + 「## 变更记录」及其之后。"""
    lines = text.splitlines()
    fm_end = 0
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                fm_end = idx + 1
                break
    allowed = set(range(1, fm_end + 1))
    for idx, line in enumerate(lines):
        if line.strip().startswith("## 变更记录"):
            allowed |= set(range(idx + 1, len(lines) + 1))
            break
    return allowed


def _added_line_numbers(diff: str) -> list[int]:
    """从 ``git diff -U0`` 里取出「新增行」在新文件中的行号。"""
    numbers: list[int] = []
    new_line = 0
    in_hunk = False
    for line in diff.splitlines():
        if line.startswith("@@"):
            m = _HUNK_RE.match(line)
            if m:
                new_line = int(m.group(1))
                in_hunk = True
            continue
        if not in_hunk or line.startswith(("+++", "---")):
            continue
        if line.startswith("+"):
            numbers.append(new_line)
            new_line += 1
        elif line.startswith("-"):
            continue
        else:
            new_line += 1
    return numbers


__all__ = [
    "CONFIG_NAME",
    "DEFAULT_INTENTS_DIR",
    "LEGACY_NAME",
    "Gate",
    "GateConfig",
    "LegacyConfig",
    "load_config",
    "load_legacy",
]
