"""nova-idd CLI 入口（与 nova-gui / nova-ndd 同构）。

    python -m nova_idd.main
    python <path>/src/nova_idd/main.py        # 源文件直跑

这是 IDD 门禁工具链入口，不是 0.1.0 已退场的 QML 桌面骨架；
仅转调 ``nova_idd.cli.main``，不含任何 Qt / QML 代码。
"""
from __future__ import annotations

import sys
from pathlib import Path

# 两种运行方式都要可用：
#   1) python -m nova_idd.main             （有包上下文，直接绝对导入）
#   2) python <path>/src/nova_idd/main.py  （无包上下文，先注入 src 再绝对导入）
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nova_idd.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
