"""意图模板：唯一模板源 + 渲染。

模板只有一份（本包的 ``templates/``，作为 package-data 随 wheel 走），
按层级渲染。为什么不是「每个层级一份手写文档 + 一份校验器」——那样模板与
校验器会各自演进然后漂移，最后模板生成的东西过不了自己的门禁。这里
``render()`` 出来之后立刻用同一套 ``check_*`` 自检（见 CLI ``new``）。
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from .errors import NovaIddConfigError
from .intent import ID_RE, LEVELS

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
LEVEL_FILES = {
    "L1": "intent-L1.md",
    "L2": "intent-L2.md",
    "L3": "intent-L3.md",
    "L4": "intent-L4.md",
    "L5": "intent-L5.md",
}
CHECKLIST_FILE = "intent-review-checklist.md"

_PLACEHOLDERS = ("{{ID}}", "{{TITLE}}", "{{OWNER}}", "{{DATE}}", "{{COVERS}}")


def template_path(level: str) -> Path:
    if level not in LEVEL_FILES:
        raise NovaIddConfigError(f"level 必须是 {LEVELS} 之一，得到 {level!r}")
    path = TEMPLATES_DIR / LEVEL_FILES[level]
    if not path.is_file():  # pragma: no cover - 打包漏文件时才会发生
        raise NovaIddConfigError(f"模板缺失：{path}（检查 package-data 是否含 templates/*.md）")
    return path


def load_template(level: str) -> str:
    return template_path(level).read_text(encoding="utf-8")


def checklist() -> str:
    path = TEMPLATES_DIR / CHECKLIST_FILE
    if not path.is_file():  # pragma: no cover
        raise NovaIddConfigError(f"评审清单缺失：{path}")
    return path.read_text(encoding="utf-8")


def module_of(intent_id: str) -> str:
    m = ID_RE.match(intent_id)
    if not m:
        raise NovaIddConfigError(
            f"ID 不符合 INT-L{{1-5}}-{{模块}}-{{三位序号}}：{intent_id!r}"
        )
    return m.group(2)


def render(
    level: str,
    *,
    intent_id: str,
    title: str,
    owner: str,
    covers: tuple[str, ...] = (),
    today: date | None = None,
) -> str:
    """渲染一份可提交的意图文档（`status: draft`）。"""
    m = ID_RE.match(intent_id)
    if not m:
        raise NovaIddConfigError(
            f"ID 不符合 INT-L{{1-5}}-{{模块}}-{{三位序号}}：{intent_id!r}"
        )
    if f"L{m.group(1)}" != level:
        raise NovaIddConfigError(f"ID {intent_id} 的层级与 --level {level} 不一致")
    if level == "L5" and covers:
        raise NovaIddConfigError("L5 是全局意图，不接受 --covers")
    if level != "L5" and not covers:
        raise NovaIddConfigError(f"{level} 意图必须至少给一条 --covers")
    if not title.strip():
        raise NovaIddConfigError("--title 不能为空")
    if not owner.strip():
        raise NovaIddConfigError("--owner 不能为空")

    text = load_template(level)
    block = "\n".join(f'  - "{c}"' for c in covers)
    values = {
        "{{ID}}": intent_id,
        "{{TITLE}}": title.strip(),
        "{{OWNER}}": owner.strip(),
        "{{DATE}}": (today or date.today()).isoformat(),
        "{{COVERS}}": block,
    }
    for key, value in values.items():
        text = text.replace(key, value)
    left = [p for p in _PLACEHOLDERS if p in text]
    if left:  # pragma: no cover - 模板写错时才会发生
        raise NovaIddConfigError(f"模板残留占位符 {left}")
    return text


def default_path(root: Path | str, intents_dir: str, intent_id: str) -> Path:
    return Path(root) / intents_dir / f"{intent_id}.md"


__all__ = [
    "CHECKLIST_FILE",
    "LEVEL_FILES",
    "TEMPLATES_DIR",
    "checklist",
    "default_path",
    "load_template",
    "module_of",
    "render",
    "template_path",
]
