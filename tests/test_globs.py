"""covers 的 glob 语义。"""

from __future__ import annotations

import pytest

from nova_idd.globs import glob_to_regex, match_any, match_glob


@pytest.mark.parametrize(
    "pattern, path, hit",
    [
        ("src/*.py", "src/a.py", True),
        ("src/*.py", "src/sub/a.py", False),  # * 不跨 /
        ("src/**", "src/sub/deep/a.py", True),
        ("src/**/*.py", "src/a.py", True),  # **/ 允许零层
        ("src/**/*.py", "src/sub/a.py", True),
        ("src/**/db/*.py", "src/db/x.py", True),
        ("src/?.py", "src/a.py", True),
        ("src/?.py", "src/ab.py", False),
        ("src/a+b.py", "src/a+b.py", True),  # 正则元字符被转义
        ("src/a+b.py", "src/aab.py", False),
        ("docs/intent/INT-*.md", "docs/intent/INT-L2-X-001.md", True),
    ],
)
def test_match_glob(pattern: str, path: str, hit: bool) -> None:
    assert match_glob(pattern, path) is hit


def test_backslash_normalized() -> None:
    assert match_glob("src/*.py", "src\\a.py") is True


def test_match_any() -> None:
    assert match_any(("a/**", "b/*.py"), "b/x.py") is True
    assert match_any(("a/**", "b/*.py"), "c/x.py") is False


def test_regex_anchored() -> None:
    regex = glob_to_regex("src/*.py")
    assert regex.startswith("^") and regex.endswith("$")
