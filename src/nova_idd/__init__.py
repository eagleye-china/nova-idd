"""nova-idd · 意图驱动开发（IDD）门禁工具链。

零第三方依赖 —— 门禁要能跑在纯 Python 仓、无 GUI 的 CI 容器、以及任何
第三方仓库里；把 Qt 拖进来会让「提交一次代码先装 200 MB」成为现实。

法源：``docs/IDD_ENTERPRISE.md``。
"""

from __future__ import annotations

from .__about__ import __title__, __version__
from .changeset import Change, Changeset, Git
from .gate import Gate, GateConfig, LegacyConfig
from .intent import LEVELS, Intent, section_text
from .report import Issue, Report

__all__ = [
    "LEVELS",
    "Change",
    "Changeset",
    "Gate",
    "GateConfig",
    "Git",
    "Intent",
    "Issue",
    "LegacyConfig",
    "Report",
    "__title__",
    "__version__",
    "section_text",
]
