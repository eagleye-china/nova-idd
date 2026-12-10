"""测试辅助：造意图文档、造临时 git 仓。

不用 mock 代替 git —— R2b 的判据是「diff 的新增行落在哪个区间」，
mock 掉 git 就等于把要测的东西测掉了。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

BODY = """
## 目标

给上层提供一个只做加法的计算器。

## 边界

- 能：整数相加
- **不能**：不做减法（故意保持最小面）

## 契约

见 metadata。

## 质量基线

| 项 | 基线 | 如何验证 |
|---|---|---|
| 复杂度 | O(1) | 目视 |

## 取舍与降级

- 放弃减法，因为本意图只想验证门禁链路。

## 验收

- [x] add(1, 2) == 3

## 红线

- 不得 import 数据库

## 变更记录

- 2026-12-09 首次起草。
"""


def build_intent(
    intent_id: str = "INT-L2-Demo-001",
    level: str = "L2",
    status: str = "final",
    covers: tuple[str, ...] | None = ("src/demo.py",),
    contract: list[str] | None = None,
    contract_removed: list[str] | None = None,
    depends: list[str] | None = None,
    supersedes: str | None = None,
    signoff: dict[str, str] | None = None,
    review: dict[str, str] | None = None,
    revision: int = 1,
    title: str = "演示",
    owner: str = "t@e.com",
    body: str | None = None,
) -> str:
    """造一份意图文档文本（默认是一份能过门的 final L2）。"""
    lines = ["---", f"id: {intent_id}", f"level: {level}", f'title: "{title}"']
    lines += [f"status: {status}", f"owner: {owner}", f"revision: {revision}"]
    if covers is not None:
        lines.append("covers:")
        lines.extend(f'  - "{c}"' for c in covers)
    if contract is not None:
        if contract:
            lines.append("contract:")
            lines.extend(f'  - "{t}"' for t in contract)
        else:
            lines.append("contract: []")
    if contract_removed:
        lines.append("contract_removed:")
        lines.extend(f'  - "{t}"' for t in contract_removed)
    if depends:
        lines.append("depends:")
        lines.extend(f"  - {d}" for d in depends)
    if supersedes:
        lines.append(f"supersedes: {supersedes}")
    if signoff is not None:
        lines.append("signoff:")
        for key in ("by", "at", "commit"):
            lines.append(f'  {key}: "{signoff.get(key, "")}"')
    if review is not None:
        lines.append("review:")
        for key in ("by", "at"):
            lines.append(f'  {key}: "{review.get(key, "")}"')
    lines.append("---")
    return "\n".join(lines) + "\n" + (BODY if body is None else body)


DEFAULT_SIGNOFF = {"by": "t@e.com", "at": "2026-12-09T14:50:00+08:00", "commit": ""}
DEFAULT_REVIEW = {"by": "t@e.com", "at": "2026-12-09T14:49:00+08:00"}


# --------------------------------------------------------------------------
# git
# --------------------------------------------------------------------------
def git(root: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=False
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 失败：{proc.stderr}")
    return proc.stdout.strip()


def init_repo(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q")
    git(root, "config", "user.email", "t@e.com")
    git(root, "config", "user.name", "T")
    git(root, "config", "commit.gpgsign", "false")
    (root / "docs" / "intent").mkdir(parents=True, exist_ok=True)
    return root


def commit(root: Path, message: str = "c") -> str:
    git(root, "add", "-A")
    git(root, "commit", "-qm", message)
    return git(root, "rev-parse", "--short", "HEAD")


def write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def rules(report) -> list[str]:
    return [i.rule for i in report.issues]


def codes(report) -> list[str]:
    return [i.code for i in report.issues]


def errors(report) -> list[str]:
    return [i.code for i in report.errors]
