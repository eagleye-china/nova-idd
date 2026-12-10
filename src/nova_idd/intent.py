"""意图文档（``INT-*.md``）：解析、结构校验、段落读取。

设计原则是 **fail-closed**：front-matter 里出现本解析器不认识的写法时
直接报错退出（退出码 2），而不是静默忽略半个字段。理由很实际 ——
「静默忽略」会让一个拼错的 ``signof:`` 变成「没有签署」或者更糟的
「看起来签了」，两种都比当场报错昂贵得多。

支持的写法只有三种（见 docs/IDD_ENTERPRISE.md §3.2）：

.. code-block:: text

    key: value                  # 标量
    key:                        # 列表
      - item
    key:                        # 一层子映射（不允许再嵌套）
      sub: value

不支持：多行折叠 ``|``/``>``、锚点 ``&``/``*``、标签 ``!!``、列表内子映射、
制表符缩进。以上任何一种出现都抛 :class:`NovaIddSyntaxError`。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .errors import NovaIddSyntaxError
from .report import Issue

LEVELS = ("L1", "L2", "L3", "L4", "L5")
STATUSES = ("draft", "review", "final", "superseded")
FINAL = "final"

ID_RE = re.compile(r"^INT-L([1-5])-([A-Za-z][A-Za-z0-9_.]*)-(\d{3})$")

_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):(.*)$")
_ITEM_RE = re.compile(r"^[ ]+-[ ]+(.*)$")
_SUB_RE = re.compile(r"^[ ]+([A-Za-z_][A-Za-z0-9_-]*):(.*)$")
_H2_RE = re.compile(r"^##[ ]+(.+?)[ ]*$")
_CHECKBOX_RE = re.compile(r"^[ ]*-[ ]+\[([ xX])\][ ]*(.*)$")

#: 各层级必须出现的正文段落（顺序即模板顺序）。
#: L1 不要求「红线」（单函数层面谈红线过重）；L5 不要求「契约」（全局哲学无签名面）。
REQUIRED_SECTIONS: dict[str, tuple[str, ...]] = {
    "L1": ("目标", "边界", "契约", "质量基线", "取舍与降级", "验收"),
    "L2": ("目标", "边界", "契约", "质量基线", "取舍与降级", "验收", "红线"),
    "L3": ("目标", "边界", "契约", "质量基线", "取舍与降级", "验收", "红线"),
    "L4": ("目标", "边界", "契约", "质量基线", "取舍与降级", "验收", "红线"),
    "L5": ("目标", "边界", "质量基线", "取舍与降级", "验收", "红线"),
}

#: 封版（final）时必须非空且可勾选的段落。
FINAL_SECTIONS = ("取舍与降级", "验收")

REQUIRED_KEYS = ("id", "level", "title", "status", "owner", "revision")


# --------------------------------------------------------------------------
# front-matter 解析
# --------------------------------------------------------------------------
def _coerce(raw: str, where: str) -> Any:
    """把标量文本转成 str / int / bool / 空容器。"""
    s = raw.strip()
    if not s:
        return ""
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        return s[1:-1]
    if s in ("[]", "{}"):
        return [] if s == "[]" else {}
    low = s.lower()
    if low in ("true", "false"):
        return low == "true"
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if s.startswith(("|", ">", "&", "*", "!!")):
        raise NovaIddSyntaxError(
            f"{where}: 不支持的 YAML 写法 {s[:12]!r}（本解析器只认 key: value / 列表 / 一层子映射）"
        )
    return s


def parse_front_matter(block: str, where: str = "<front-matter>") -> dict[str, Any]:
    """解析 ``---`` 之间的元数据块。语法受限，越界即报错。"""
    meta: dict[str, Any] = {}
    lines = block.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        line = raw.rstrip()
        i += 1
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if raw[:1] in (" ", "\t"):
            raise NovaIddSyntaxError(f"{where}: 第 {i} 行缩进无归属：{raw!r}")
        m = _KEY_RE.match(line)
        if not m:
            raise NovaIddSyntaxError(f"{where}: 第 {i} 行不是 'key: value' 形式：{raw!r}")
        key, rest = m.group(1), m.group(2)
        if key in meta:
            raise NovaIddSyntaxError(f"{where}: 重复键 {key!r}（第 {i} 行）")
        if rest.strip():
            meta[key] = _coerce(rest, where)
            continue

        # 块：向后收集缩进行
        chunk: list[str] = []
        while i < len(lines):
            nxt = lines[i]
            if not nxt.strip():
                i += 1
                continue
            if nxt[:1] not in (" ", "\t"):
                break
            if nxt.startswith("\t"):
                raise NovaIddSyntaxError(f"{where}: 第 {i + 1} 行用制表符缩进，请改用空格")
            chunk.append(nxt)
            i += 1
        if not chunk:
            meta[key] = ""
            continue
        if _ITEM_RE.match(chunk[0]):
            items: list[Any] = []
            for offset, item in enumerate(chunk):
                mi = _ITEM_RE.match(item)
                if not mi:
                    raise NovaIddSyntaxError(
                        f"{where}: 列表 {key!r} 的第 {offset + 1} 项不是 '- xxx'：{item!r}"
                    )
                items.append(_coerce(mi.group(1), where))
            meta[key] = items
            continue
        sub: dict[str, Any] = {}
        for offset, entry in enumerate(chunk):
            ms = _SUB_RE.match(entry)
            if not ms:
                raise NovaIddSyntaxError(
                    f"{where}: 子映射 {key!r} 的第 {offset + 1} 行无法解析：{entry!r}"
                )
            if ms.group(1) in sub:
                raise NovaIddSyntaxError(f"{where}: 子映射 {key!r} 重复键 {ms.group(1)!r}")
            sub[ms.group(1)] = _coerce(ms.group(2), where)
        meta[key] = sub
    return meta


def split_document(text: str, where: str = "<intent>") -> tuple[dict[str, Any], str]:
    """把整篇文档拆成 (元数据, 正文)。"""
    if text.startswith("\ufeff"):
        text = text[1:]
    lines = text.splitlines()
    start = 0
    while start < len(lines) and not lines[start].strip():
        start += 1
    if start >= len(lines) or lines[start].strip() != "---":
        raise NovaIddSyntaxError(f"{where}: 缺少开头的 '---' front-matter 分隔符")
    end = None
    for idx in range(start + 1, len(lines)):
        if lines[idx].strip() == "---":
            end = idx
            break
    if end is None:
        raise NovaIddSyntaxError(f"{where}: front-matter 未闭合（缺少第二个 '---'）")
    meta = parse_front_matter("\n".join(lines[start + 1 : end]), where)
    body = "\n".join(lines[end + 1 :])
    return meta, body


# --------------------------------------------------------------------------
# 正文段落
# --------------------------------------------------------------------------
def section_text(body: str, name: str) -> str:
    """取 ``## name`` 段落正文（到下一个 ``## `` 为止）。不存在返回空串。"""
    out: list[str] = []
    inside = False
    for line in body.splitlines():
        m = _H2_RE.match(line)
        if m:
            if inside:
                break
            inside = m.group(1).strip() == name
            continue
        if inside:
            out.append(line)
    return "\n".join(out).strip()


def section_names(body: str) -> list[str]:
    return [m.group(1).strip() for m in (_H2_RE.match(ln) for ln in body.splitlines()) if m]


def checkbox_items(body: str, name: str) -> list[tuple[bool, str]]:
    """取某段落里的 ``- [ ]`` / ``- [x]`` 条目。"""
    items: list[tuple[bool, str]] = []
    for line in section_text(body, name).splitlines():
        m = _CHECKBOX_RE.match(line)
        if m:
            items.append((m.group(1).lower() == "x", m.group(2).strip()))
    return items


def change_log_entries(body: str) -> int:
    """``## 变更记录`` 下的条目数（``- `` 开头的非空行）。"""
    return sum(
        1 for line in section_text(body, "变更记录").splitlines() if line.strip().startswith("- ")
    )


# --------------------------------------------------------------------------
# 意图模型
# --------------------------------------------------------------------------
def _as_tuple(value: Any) -> tuple[str, ...]:
    if value in (None, "", [], {}):
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, list):
        return tuple(str(v) for v in value)
    raise NovaIddSyntaxError(f"期望列表，得到 {type(value).__name__}: {value!r}")


def _as_dict(value: Any) -> dict[str, str]:
    if value in (None, "", {}, []):
        return {}
    if not isinstance(value, dict):
        raise NovaIddSyntaxError(f"期望子映射，得到 {type(value).__name__}: {value!r}")
    return {str(k): str(v) for k, v in value.items()}


@dataclass
class Intent:
    """一份意图文档。``path`` 为仓库相对路径（posix）。"""

    id: str
    level: str
    title: str
    status: str
    owner: str
    revision: int
    body: str
    path: str
    covers: tuple[str, ...] = ()
    contract: tuple[str, ...] | None = None
    contract_removed: tuple[str, ...] = ()
    depends: tuple[str, ...] = ()
    supersedes: str = ""
    signoff: dict[str, str] = field(default_factory=dict)
    review: dict[str, str] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)

    # -- 派生属性 ---------------------------------------------------------
    @property
    def is_final(self) -> bool:
        return self.status == FINAL

    @property
    def module(self) -> str:
        m = ID_RE.match(self.id)
        return m.group(2) if m else ""

    @property
    def has_contract(self) -> bool:
        return self.contract is not None

    def sections(self) -> list[str]:
        return section_names(self.body)

    # -- 构造 -------------------------------------------------------------
    @classmethod
    def from_text(cls, text: str, path: str = "<text>") -> Intent:
        """从字符串构造（测试与模板自检用，不碰磁盘）。"""
        where = path
        meta, body = split_document(text, where)
        missing = [k for k in REQUIRED_KEYS if k not in meta]
        if missing:
            raise NovaIddSyntaxError(f"{where}: 缺少必填键 {missing}")
        try:
            revision = int(meta["revision"])
        except (TypeError, ValueError) as exc:
            raise NovaIddSyntaxError(f"{where}: revision 必须是整数，得到 {meta['revision']!r}") from exc
        contract = None if "contract" not in meta else _as_tuple(meta["contract"])
        return cls(
            id=str(meta["id"]),
            level=str(meta["level"]),
            title=str(meta["title"]),
            status=str(meta["status"]),
            owner=str(meta["owner"]),
            revision=revision,
            body=body,
            path=str(path).replace("\\", "/"),
            covers=_as_tuple(meta.get("covers")),
            contract=contract,
            contract_removed=_as_tuple(meta.get("contract_removed")),
            depends=_as_tuple(meta.get("depends")),
            supersedes=str(meta.get("supersedes") or ""),
            signoff=_as_dict(meta.get("signoff")),
            review=_as_dict(meta.get("review")),
            meta=meta,
        )

    @classmethod
    def parse(cls, path: Path, root: Path | None = None) -> Intent:
        where = str(path)
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError as exc:  # pragma: no cover - 权限/编码类问题
            raise NovaIddSyntaxError(f"{where}: 读取失败 {exc}") from exc
        rel = path
        if root is not None:
            try:
                rel = path.relative_to(root)
            except ValueError:  # pragma: no cover - 路径不在 root 下
                rel = path
        return cls.from_text(text, rel.as_posix())


# --------------------------------------------------------------------------
# 结构校验（R4a / R4c / R2a）
# --------------------------------------------------------------------------
def _parse_iso(value: str) -> datetime | None:
    raw = value.strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def check_identity(intent: Intent) -> list[Issue]:
    """R4a：ID 格式、层级一致、状态合法、revision 正数。"""
    out: list[Issue] = []
    p = intent.path

    def err(code: str, msg: str) -> None:
        out.append(Issue("R4a", "error", code, p, msg))

    m = ID_RE.match(intent.id)
    if not m:
        err("ID-FORMAT", f"ID 不符合 INT-L{{1-5}}-{{模块}}-{{三位序号}}：{intent.id!r}")
    else:
        if f"L{m.group(1)}" != intent.level:
            err("ID-LEVEL", f"ID 层级 L{m.group(1)} 与 level={intent.level} 不一致")
        if not intent.path.endswith(f"{intent.id}.md"):
            err("ID-FILENAME", f"文件名必须等于 ID：期望 {intent.id}.md，实际 {p}")
    if intent.level not in LEVELS:
        err("LEVEL", f"level 必须是 {LEVELS} 之一，得到 {intent.level!r}")
    if intent.status not in STATUSES:
        err("STATUS", f"status 必须是 {STATUSES} 之一，得到 {intent.status!r}")
    if intent.revision < 1:
        err("REVISION", f"revision 必须 >= 1，得到 {intent.revision}")
    if intent.level == "L5" and intent.covers:
        err("L5-COVERS", "L5 是全局意图，禁止声明 covers（否则会被 R1 误当目录级覆盖）")
    if intent.level != "L5" and not intent.covers:
        err("COVERS-EMPTY", f"{intent.level} 意图必须声明至少一条 covers")
    if intent.level == "L2" and intent.contract is None:
        err("CONTRACT-MISSING", "L2 组件意图必须声明 contract（可以是空列表 []）")
    if intent.contract is not None and intent.level == "L5":
        err("CONTRACT-L5", "L5 不涉及签名面，禁止声明 contract")
    return out


def check_final(intent: Intent) -> list[Issue]:
    """R2a：封版必须有签署、验收可勾选、取舍非空。"""
    if not intent.is_final:
        return []
    out: list[Issue] = []
    p = intent.path

    def err(code: str, msg: str) -> None:
        out.append(Issue("R2a", "error", code, p, msg))

    for key in ("by", "at", "commit"):
        if not str(intent.signoff.get(key, "")).strip():
            err("SIGNOFF-INCOMPLETE", f"final 意图缺 signoff.{key}")
    if not str(intent.review.get("by", "")).strip():
        err("REVIEW-MISSING", "final 意图缺 review.by（评审留痕）")
    at = _parse_iso(str(intent.signoff.get("at", "")))
    if intent.signoff.get("at") and at is None:
        err("SIGNOFF-AT", f"signoff.at 不是 ISO 8601 时间：{intent.signoff.get('at')!r}")
    if at is not None and at.date() > date.today():
        err("SIGNOFF-FUTURE", f"signoff.at 晚于今天（{at.date()}），签署时间不可穿越")

    for name in FINAL_SECTIONS:
        text = section_text(intent.body, name)
        if not text:
            err("SECTION-EMPTY", f"final 意图的「## {name}」段落为空")
    if not checkbox_items(intent.body, "验收"):
        err("ACCEPTANCE-NONE", "「## 验收」必须含至少一条 '- [ ]' 可勾选条目")
    if intent.revision > 1 and change_log_entries(intent.body) < intent.revision - 1:
        out.append(
            Issue(
                "W3",
                "warning",
                "CHANGELOG-SHORT",
                p,
                f"revision={intent.revision} 但「## 变更记录」只有 "
                f"{change_log_entries(intent.body)} 条（应 >= {intent.revision - 1}）",
            )
        )
    return out


def check_missing_sections(intent: Intent) -> list[Issue]:
    """W2 的姊妹项：缺段落只警告，因为存量意图可能按旧模板写。"""
    want = REQUIRED_SECTIONS.get(intent.level, ())
    have = set(intent.sections())
    missing = [name for name in want if name not in have]
    if not missing:
        return []
    return [
        Issue(
            "W-SEC",
            "warning",
            "SECTION-MISSING",
            intent.path,
            f"{intent.level} 意图缺段落 {missing}",
        )
    ]


def check_supersede(intent: Intent, ids: set[str], by_id: dict[str, Intent]) -> list[Issue]:
    """R4c：取代链完整。"""
    if not intent.supersedes:
        return []
    target = intent.supersedes
    p = intent.path
    if target not in ids:
        return [Issue("R4c", "error", "SUPERSEDE-MISSING", p, f"supersedes 指向不存在的意图 {target}")]
    other = by_id[target]
    if other.status != "superseded":
        return [
            Issue(
                "R4c",
                "error",
                "SUPERSEDE-STATUS",
                p,
                f"被 {intent.id} 取代的 {target} 未标 status: superseded（实际 {other.status}）",
            )
        ]
    return []


__all__ = [
    "FINAL",
    "FINAL_SECTIONS",
    "ID_RE",
    "LEVELS",
    "REQUIRED_KEYS",
    "REQUIRED_SECTIONS",
    "STATUSES",
    "Intent",
    "change_log_entries",
    "checkbox_items",
    "check_final",
    "check_identity",
    "check_missing_sections",
    "check_supersede",
    "parse_front_matter",
    "section_names",
    "section_text",
    "split_document",
]
