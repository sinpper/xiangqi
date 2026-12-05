"""移动端启动入口。

桌面调试：
    cd mobile
    python main.py
Android 由 buildozer 打包后同一入口启动。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault("KIVY_NO_ARGS", "1")

from ui.app import XiangqiApp  # noqa: E402


if __name__ == "__main__":
    XiangqiApp().run()
