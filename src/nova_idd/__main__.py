"""``python -m nova_idd`` 入口；源文件直跑同样可用。

两种运行方式都要可用：
  1) python -m nova_idd                （有包上下文）
  2) python <path>/src/nova_idd/__main__.py  （无包上下文，先注入 src）
"""
from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nova_idd.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
