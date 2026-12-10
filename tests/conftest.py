"""共享 fixture：把 tests/ 加入 sys.path，便于 `from helpers import ...`。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import init_repo  # noqa: E402


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """一个已 init + 配好 user 的空仓（含 docs/intent/）。"""
    return init_repo(tmp_path / "repo")
