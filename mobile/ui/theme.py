"""移动端视觉基础：颜色、字体、尺寸。

风格参考 Windows 11：浅灰背景、白色圆角卡片、蓝色强调色、
低对比描边和克制的阴影。
"""
from __future__ import annotations

from pathlib import Path

from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.utils import get_color_from_hex

ASSETS = Path(__file__).resolve().parent.parent / "assets"
ASSETS_DIR = str(ASSETS)
FONT_PATH = ASSETS / "fonts" / "NotoSansSC.ttf"
FONT_NAME = "CJK"


def _c(value: str):
    return get_color_from_hex(value)


BG = _c("#F3F3F3")
CARD = _c("#FFFFFF")
CARD_ALT = _c("#FAFAFA")
BORDER = _c("#E4E4E4")
TEXT = _c("#1B1B1B")
SUB = _c("#616161")
MUTED = _c("#8A8A8A")
ACCENT = _c("#0067C0")
ACCENT_DARK = _c("#005A9E")
ACCENT_SOFT = _c("#E8F2FC")
BLUE_SOFT = _c("#F2F8FE")
RED = _c("#B8322A")
RED_SOFT = _c("#FBEDEC")
GREEN = _c("#0F7B3E")
GREEN_SOFT = _c("#EAF6EF")
GOLD = _c("#B08A5A")
DANGER = _c("#C42B1C")
SHADOW = (0, 0, 0, 0.08)
BOARD_TOP = _c("#FFFDF8")
BOARD_BOTTOM = _c("#F5E6CB")
BOARD_EDGE = _c("#D8C3A0")
GRID = _c("#B99A6B")


def register_font() -> str:
    global FONT_NAME
    if FONT_PATH.exists():
        try:
            LabelBase.register(name="CJK", fn_regular=str(FONT_PATH))
            FONT_NAME = "CJK"
            return FONT_NAME
        except Exception:
            pass
    FONT_NAME = "Roboto"
    return FONT_NAME


def apply_theme() -> str:
    Window.clearcolor = BG
    Window.softinput_mode = "below_target"
    return register_font()


def rgba(color, alpha: float):
    return color[0], color[1], color[2], float(alpha)


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


__all__ = [
    "ASSETS", "FONT_PATH", "FONT_NAME", "BG", "CARD", "CARD_ALT", "BORDER",
    "TEXT", "SUB", "MUTED", "ACCENT", "ACCENT_DARK", "ACCENT_SOFT",
    "BLUE_SOFT", "RED", "RED_SOFT", "GREEN", "GREEN_SOFT", "GOLD",
    "DANGER", "SHADOW", "BOARD_TOP", "BOARD_BOTTOM", "BOARD_EDGE", "GRID",
    "dp", "sp", "register_font", "apply_theme", "rgba", "clamp",
]
