#!/usr/bin/env python3
"""nova-idd 自守门禁。

管门禁的工具，自己也得被门禁管。这里判的每一件事，都是「如果坏了，
用户会在最难受的时候发现」的那一类：模板缺一件、依赖偷偷变重、
脚本入口没声明、版本三方不一致、某条判据没有回归。
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "nova_idd"
TEMPLATES = SRC / "templates"
sys.path.insert(0, str(ROOT / "src"))

from nova_idd.__about__ import __version__  # noqa: E402
from nova_idd.intent import (  # noqa: E402
    LEVELS,
    Intent,
    check_identity,
    check_missing_sections,
)
from nova_idd.templates import CHECKLIST_FILE, LEVEL_FILES, render  # noqa: E402

checks: list[tuple[str, bool, str]] = []
errors: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    checks.append((name, ok, detail))
    if not ok:
        errors.append(f"{name}: {detail}")


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def main() -> int:
    pyproject = tomllib.loads(read("pyproject.toml"))
    project = pyproject["project"]

    # 1) 版本三方一致
    version = project["version"]
    check("pyproject 版本 = __about__", version == __version__, f"{version} != {__version__}")
    changelog = read("CHANGELOG.md")
    m = re.search(r"^## \[(\d+\.\d+\.\d+)\]", changelog, re.M)
    check("CHANGELOG 最新段 = 版本", bool(m) and m.group(1) == version,
          f"CHANGELOG 最新 {m.group(1) if m else '无'}")

    # 2) 零第三方依赖
    check("dependencies 为空", project.get("dependencies") == [],
          f"实际 {project.get('dependencies')}")
    third_party = _third_party_imports()
    check("源码零第三方 import", not third_party, f"发现 {sorted(third_party)}")

    # 3) 脚本入口
    scripts = project.get("scripts", {})
    check("声明 nova-idd 入口", scripts.get("nova-idd") == "nova_idd.cli:main",
          f"实际 {scripts}")
    check("有 __main__.py", (SRC / "__main__.py").is_file())
    for entry in ("main.py", "__main__.py", "cli.py"):
        text = (SRC / entry).read_text(encoding="utf-8")
        check(
            f"{entry} 支持源文件直跑（无包上下文）",
            '__package__ in (None, "")' in text
            and "sys.path.insert" in text
            and "from nova_idd" in text
            and not any(
                line.strip().startswith("from .") for line in text.splitlines()
            ),
        )
    check(
        "cli.py 有直跑执行块",
        'if __name__ == "__main__":' in (SRC / "cli.py").read_text(encoding="utf-8"),
    )

    # 4) 模板六件 + 渲染自洽
    expected = set(LEVEL_FILES.values()) | {CHECKLIST_FILE}
    actual = {p.name for p in TEMPLATES.glob("*.md")}
    check("模板六件齐备", actual == expected, f"缺 {expected - actual} 多 {actual - expected}")
    broken: list[str] = []
    for level in LEVELS:
        covers = () if level == "L5" else ("src/demo.py",)
        try:
            text = render(level, intent_id=f"INT-{level}-Demo-001", title="t", owner="o",
                          covers=covers)
            intent = Intent.from_text(text, f"docs/intent/INT-{level}-Demo-001.md")
        except Exception as exc:  # noqa: BLE001
            broken.append(f"{level}: {exc}")
            continue
        for issue in check_identity(intent) + check_missing_sections(intent):
            if issue.is_error:
                broken.append(f"{level}: {issue.code}")
    check("模板渲染物过自身校验", not broken, "; ".join(broken))
    check("L5 模板无 covers/contract",
          "covers:" not in (TEMPLATES / "intent-L5.md").read_text(encoding="utf-8")
          and "contract:" not in (TEMPLATES / "intent-L5.md").read_text(encoding="utf-8"))

    # 5) 打包：模板必须随包走
    package_data = pyproject.get("tool", {}).get("setuptools", {}).get("package-data", {})
    check("package-data 含 templates", "templates/*.md" in package_data.get("nova_idd", []),
          f"实际 {package_data.get('nova_idd')}")

    # 6) pre-commit 钩子与 CLI 一致
    hooks = (ROOT / ".pre-commit-hooks.yaml").read_text(encoding="utf-8")
    check("钩子引用 nova-idd check", "entry: nova-idd check --staged" in hooks)
    check("钩子声明 pre-commit 阶段", "stages: [pre-commit]" in hooks)

    # 7) 法源文档
    doc = read("docs/IDD_ENTERPRISE.md")
    for section in ("## 1 四条铁律", "## 6 门禁 R1–R4", "## 9 渐进收编", "## 13 反模式清单"):
        check(f"法源含「{section}」", section in doc)
    check("法源写明不做语义漂移", "不做语义漂移检测" in doc)

    # 8) 每条判据都有回归
    tests = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "tests").glob("test_*.py"))
    for code in (
        "UNCOVERED",
        "NEW-NEEDS-INTENT",
        "SIGNOFF-INCOMPLETE",
        "SILENT-EDIT",
        "CONTRACT-ADDED",
        "CONTRACT-REMOVED",
        "ID-DUP",
        "DANGLING-COVERS",
        "SUPERSEDE-MISSING",
        "LEGACY-SKIP",
        "COVERAGE-LOW",
    ):
        check(f"回归覆盖 {code}", code in tests)

    # 9) 残影：0.1.0 的桌面骨架必须已退场（按内容识别，不按文件名一刀切）
    for ghost in ("qml", "ui", "resources", "utils"):
        check(f"无残影 {ghost}", not (SRC / ghost).exists())
    main_text = (SRC / "main.py").read_text(encoding="utf-8")
    skeleton_tokens = ("PySide6", "QtQuick", "QQmlApplicationEngine", "QGuiApplication")
    check(
        "main.py 无 0.1.0 桌面骨架残留（非 QML/Qt）",
        not any(token in main_text for token in skeleton_tokens),
        f"命中 {[t for t in skeleton_tokens if t in main_text]}",
    )
    check("main.py 仅转调 CLI 入口", "from nova_idd.cli import main" in main_text)

    # 10) 双 README
    check("README 双语存在", (ROOT / "README.md").is_file() and (ROOT / "README_zh.md").is_file())
    check("README_zh 提到 nova-idd check", "nova-idd check" in read("README_zh.md"))

    # 输出
    width = max(len(name) for name, _, _ in checks)
    for name, ok, detail in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {name.ljust(width)}  {'' if ok else detail}")
    print(f"\n{len(checks) - len(errors)}/{len(checks)} " +
          ("ALL GREEN" if not errors else f"FAILED ({len(errors)})"))
    return 0 if not errors else 1


def _third_party_imports() -> set[str]:
    stdlib = set(sys.stdlib_module_names)
    allowed = stdlib | {"nova_idd"}
    found: set[str] = set()
    for path in SRC.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    found.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
    return found - allowed


if __name__ == "__main__":
    sys.exit(main())
