"""`covers` 的 glob 语义（自定义，不用 fnmatch）。

``fnmatch`` 的 ``*`` 会跨 ``/``，用它来写 ``src/*.py`` 会把整棵子树都算进去，
导致「L2 组件意图 covers 到整个仓库」这种隐性降级。所以自己转正则，
只给三条规则（见 docs/IDD_ENTERPRISE.md §4.1）：

=================  ===============================================
``*``              单层内任意字符，不跨 ``/``
``**``             任意层（含零层），跨 ``/``
``**/``            零层或多层目录（``src/**/a.py`` 能命中 ``src/a.py``）
``?``              单层内一个字符
=================  ===============================================
"""

from __future__ import annotations

import re

_SPECIAL = set(".+()|^$\\[]{}")


def glob_to_regex(pattern: str) -> str:
    """把 covers 写法转成锚定正则（大小写敏感）。"""
    out: list[str] = []
    i = 0
    n = len(pattern)
    while i < n:
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
            continue
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        ch = pattern[i]
        if ch == "*":
            out.append("[^/]*")
        elif ch == "?":
            out.append("[^/]")
        elif ch in _SPECIAL:
            out.append("\\" + ch)
        else:
            out.append(ch)
        i += 1
    return "^" + "".join(out) + "$"


def match_glob(pattern: str, path: str) -> bool:
    """``path`` 是否命中 ``pattern``。路径统一按 posix 归一（反斜杠转正斜杠）。"""
    return re.match(glob_to_regex(pattern), path.replace("\\", "/")) is not None


def match_any(patterns: tuple[str, ...] | list[str], path: str) -> bool:
    return any(match_glob(p, path) for p in patterns)


__all__ = ["glob_to_regex", "match_any", "match_glob"]
