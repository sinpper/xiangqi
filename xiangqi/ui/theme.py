"""Win11 风格配色、字体与全局样式。"""
from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor, QFont, QFontDatabase, QIcon, QLinearGradient, QPainter, QPainterPath,
    QPen, QPixmap, QPolygonF,
)
from PyQt5.QtWidgets import QApplication

BG = "#F3F3F3"
CARD = "#FFFFFF"
CARD_SOFT = "#F8F8F8"
BORDER = "#E4E4E4"
BORDER_STRONG = "#D4D4D4"
TEXT = "#1B1B1B"
SUBTEXT = "#616161"
MUTED = "#8A8A8A"
ACCENT = "#0067C0"
ACCENT_HOVER = "#1975C5"
ACCENT_PRESSED = "#005A9E"
ACCENT_SOFT = "#E8F2FC"
ACCENT_BORDER = "#BBD9F2"
RED = "#B8322A"
RED_SOFT = "#FBECEA"
GREEN = "#0F7B3E"
GREEN_SOFT = "#E8F5ED"
GOLD = "#B08A5A"
BOARD_TOP = "#FFFDF8"
BOARD_BOTTOM = "#F5E6CB"
GRID = "#B99A6B"
GRID_SOFT = "#D8C3A0"
SHADOW = QColor(0, 0, 0, 30)
_CHEVRON = (Path(__file__).resolve().parents[2] / "assets" / "ui" / "chevron-down.png").as_posix()


def _font_families() -> list:
    available = set(QFontDatabase().families())
    families = []
    for name in (
        "Segoe UI Variable Display", "Segoe UI", "Microsoft YaHei UI",
        "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC",
    ):
        if name in available:
            families.append(name)
    return families or ["Sans Serif"]


_UI_FAMILIES = []


def ui_font(size: int = 10, weight: QFont.Weight = QFont.Normal) -> QFont:
    global _UI_FAMILIES
    # QFontDatabase 需要 QApplication；模块被导入时可能还没有创建。
    if not _UI_FAMILIES and QApplication.instance() is not None:
        _UI_FAMILIES = _font_families()
    font = QFont()
    font.setFamilies(_UI_FAMILIES or ["Segoe UI", "Microsoft YaHei UI"])
    font.setPointSize(size)
    font.setWeight(weight)
    font.setStyleStrategy(QFont.PreferAntialias)
    return font


def chess_font(size: int, weight: QFont.Weight = QFont.Bold) -> QFont:
    available = set(QFontDatabase().families())
    for name in ("KaiTi", "STKaiti", "Kaiti SC", "Microsoft YaHei UI"):
        if name in available:
            font = QFont(name)
            font.setPointSize(size)
            font.setWeight(weight)
            font.setStyleStrategy(QFont.PreferAntialias)
            return font
    font = ui_font(size, weight)
    return font


QSS = f"""
QWidget {{
    color: {TEXT};
    font-family: "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei";
    font-size: 10pt;
}}
QWidget#Root {{
    background: {BG};
    border: 1px solid #DADADA;
    border-radius: 14px;
}}
QWidget#Root[maximized="true"] {{
    border-radius: 0;
}}
QFrame#Card {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QFrame#PlayerCard {{
    background: {CARD_SOFT};
    border: 1px solid transparent;
    border-radius: 11px;
}}
QFrame#PlayerCard[active="true"] {{
    background: {ACCENT_SOFT};
    border: 1px solid {ACCENT_BORDER};
}}
QFrame#ModeCard {{
    background: #FBFBFB;
    border: 1px solid {BORDER_STRONG};
    border-radius: 12px;
}}
QFrame#ModeCard:hover {{
    background: #F5F9FE;
    border: 1px solid #9CC4E8;
}}
QFrame#ModeCard[selected="true"] {{
    background: {ACCENT_SOFT};
    border: 2px solid {ACCENT};
}}
QLabel#ModeGlyph {{
    background: #EDF3F9;
    color: {ACCENT};
    border-radius: 12px;
    font-size: 17pt;
    font-weight: 600;
}}
QLabel#RoomAddress {{
    background: #F7F7F7;
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 9px 12px;
    color: {TEXT};
    font-size: 11pt;
    font-weight: 600;
}}
QLabel#Title {{
    font-size: 13pt;
    font-weight: 600;
    color: {TEXT};
}}
QLabel#CardTitle {{
    font-size: 11pt;
    font-weight: 600;
    color: {TEXT};
}}
QLabel#H1 {{
    font-size: 20pt;
    font-weight: 600;
    color: {TEXT};
}}
QLabel#H2 {{
    font-size: 14pt;
    font-weight: 600;
    color: {TEXT};
}}
QLabel#Sub {{
    color: {SUBTEXT};
    font-size: 9pt;
}}
QLabel#Muted {{
    color: {MUTED};
    font-size: 8.5pt;
}}
QLabel#Accent {{
    color: {ACCENT};
    font-weight: 600;
}}
QLabel#Status {{
    font-size: 11pt;
    font-weight: 600;
    color: {TEXT};
}}
QLabel#Status[alert="true"] {{
    color: {RED};
}}
QLabel#Badge {{
    background: {ACCENT_SOFT};
    color: {ACCENT};
    border-radius: 7px;
    padding: 2px 8px;
    font-size: 8.5pt;
    font-weight: 600;
}}
QLabel#BadgeRed {{
    background: {RED_SOFT};
    color: {RED};
    border-radius: 7px;
    padding: 2px 8px;
    font-size: 8.5pt;
    font-weight: 600;
}}
QLabel#BadgeGreen {{
    background: {GREEN_SOFT};
    color: {GREEN};
    border-radius: 7px;
    padding: 2px 8px;
    font-size: 8.5pt;
    font-weight: 600;
}}
QFrame#Divider {{
    background: #EDEDED;
    max-height: 1px;
    min-height: 1px;
    border: none;
}}
QPushButton {{
    border: none;
    outline: none;
}}
QPushButton#Primary {{
    background: {ACCENT};
    color: white;
    border-radius: 8px;
    min-height: 38px;
    padding: 0 18px;
    font-weight: 600;
}}
QPushButton#Primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#Primary:pressed {{ background: {ACCENT_PRESSED}; }}
QPushButton#Primary:disabled {{ background: #C9C9C9; color: #F5F5F5; }}
QPushButton#DangerPrimary {{
    background: #C42B1C;
    color: white;
    border-radius: 8px;
    min-height: 38px;
    padding: 0 18px;
    font-weight: 600;
}}
QPushButton#DangerPrimary:hover {{ background: #D13424; }}
QPushButton#DangerPrimary:pressed {{ background: #A92316; }}
QPushButton#Choice {{
    background: #F8F8F8;
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 10px;
    min-height: 54px;
    padding: 0 14px;
    text-align: left;
    font-size: 10.5pt;
}}
QPushButton#Choice:hover {{ background: #F2F2F2; }}
QPushButton#Choice:checked {{
    background: {ACCENT_SOFT};
    border: 1px solid {ACCENT};
    color: {ACCENT_PRESSED};
    font-weight: 600;
}}
QPushButton#Choice:disabled {{ color: #A6A6A6; background: #F7F7F7; }}
QPushButton#Secondary {{
    background: #FFFFFF;
    color: {TEXT};
    border: 1px solid {BORDER_STRONG};
    border-radius: 8px;
    min-height: 34px;
    padding: 0 12px;
}}
QPushButton#Secondary:hover {{ background: #F7F7F7; border-color: #C2C2C2; }}
QPushButton#Secondary:pressed {{ background: #EFEFEF; }}
QPushButton#Secondary:disabled {{ color: #A6A6A6; background: #F7F7F7; border-color: #E6E6E6; }}
QPushButton#Ghost {{
    background: transparent;
    color: {ACCENT};
    border-radius: 7px;
    min-height: 28px;
    padding: 0 8px;
    font-weight: 600;
}}
QPushButton#Ghost:hover {{ background: {ACCENT_SOFT}; }}
QPushButton#Ghost:disabled {{ color: #A6A6A6; background: transparent; }}
QPushButton#Arrow {{
    background: {ACCENT_SOFT};
    color: {ACCENT};
    border: 1px solid #C7E0F4;
    border-radius: 7px;
    font-size: 15px;
    font-weight: 600;
}}
QPushButton#Arrow:hover {{ background: #D9EAF9; }}
QPushButton#Arrow:disabled {{ color: #A6A6A6; background: transparent; border-color: transparent; }}
QPushButton#Danger {{
    background: #FFFFFF;
    color: {RED};
    border: 1px solid #E6C8C5;
    border-radius: 8px;
    min-height: 34px;
    padding: 0 12px;
}}
QPushButton#Danger:hover {{ background: #FDF3F2; border-color: #D9A9A4; }}
QPushButton#Danger:disabled {{ color: #C7A5A2; background: #FAFAFA; border-color: #ECE5E4; }}
QPushButton#Level {{
    background: #F7F7F7;
    color: #3A3A3A;
    border: 1px solid #E6E6E6;
    border-radius: 8px;
    min-height: 31px;
    padding: 0 6px;
    font-size: 9pt;
}}
QPushButton#Level:hover {{ background: #F0F0F0; }}
QPushButton#Level:checked {{
    background: {ACCENT_SOFT};
    color: {ACCENT_PRESSED};
    border: 1px solid {ACCENT};
    font-weight: 600;
}}
QPushButton#Level:disabled {{ color: #9A9A9A; background: #F7F7F7; border-color: #EDEDED; }}
QPushButton#Level:checked:disabled {{
    color: {ACCENT_PRESSED};
    background: {ACCENT_SOFT};
    border-color: {ACCENT_BORDER};
}}
QLineEdit {{
    background: #FFFFFF;
    border: 1px solid {BORDER_STRONG};
    border-radius: 7px;
    padding: 7px 10px;
    selection-background-color: {ACCENT};
    min-height: 22px;
}}
QLineEdit:focus {{ border: 1px solid {ACCENT}; }}
QSpinBox {{
    background: #FFFFFF;
    border: 1px solid {BORDER_STRONG};
    border-radius: 7px;
    padding: 5px 8px;
    min-height: 22px;
}}
QSpinBox:focus {{ border: 1px solid {ACCENT}; }}
QSpinBox::up-button, QSpinBox::down-button {{
    width: 18px;
    border: none;
    background: #F5F5F5;
}}
QComboBox {{
    background: #FFFFFF;
    border: 1px solid {BORDER_STRONG};
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 26px;
    color: {TEXT};
    selection-background-color: {ACCENT_SOFT};
    selection-color: {TEXT};
}}
QComboBox:hover {{ border-color: #B8B8B8; background: #FCFCFC; }}
QComboBox:focus {{ border: 1px solid {ACCENT}; }}
QComboBox:disabled {{ color: #8A8A8A; background: #F6F6F6; border-color: #E6E6E6; }}
QComboBox::drop-down {{
    width: 26px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: url("{_CHEVRON}");
    width: 12px;
    height: 12px;
    margin-right: 7px;
}}
QComboBox QAbstractItemView {{
    background: #FFFFFF;
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 4px;
    outline: none;
    selection-background-color: {ACCENT_SOFT};
    selection-color: {TEXT};
}}
QComboBox QAbstractItemView::item {{
    min-height: 30px;
    padding: 5px 10px;
    border-radius: 5px;
}}
QTableWidget {{
    background: #FFFFFF;
    border: none;
    gridline-color: transparent;
    selection-background-color: {ACCENT_SOFT};
    selection-color: {TEXT};
    alternate-background-color: #FAFAFA;
    font-size: 9pt;
}}
QTableWidget::item {{ padding: 2px 5px; border: none; }}
QHeaderView::section {{
    background: #FFFFFF;
    color: {MUTED};
    border: none;
    border-bottom: 1px solid #EDEDED;
    padding: 4px 5px;
    font-size: 8.5pt;
    font-weight: 600;
}}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #C9C9C9;
    border-radius: 4px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{ background: #ADADAD; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ height: 0px; }}
QToolTip {{
    background: #FFFFFF;
    color: {TEXT};
    border: 1px solid {BORDER};
    padding: 5px 8px;
    border-radius: 6px;
}}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setFont(ui_font(10))
    app.setStyleSheet(QSS)


def draw_app_icon(size: int = 256) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    rect = QRectF(8, 8, size - 16, size - 16)
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0, QColor("#D64A3F"))
    grad.setColorAt(1, QColor("#9E251F"))
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawRoundedRect(rect, size * 0.24, size * 0.24)
    ring = rect.adjusted(size * 0.075, size * 0.075, -size * 0.075, -size * 0.075)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#F6D9A8"), max(2, size // 40)))
    p.drawEllipse(ring)
    font = chess_font(int(size * 0.46), QFont.Bold)
    p.setFont(font)
    p.setPen(QColor("#FFF7E8"))
    p.drawText(rect, Qt.AlignCenter, "帅")
    p.end()
    return pm


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(draw_app_icon(size))
    return icon


def make_shadow(widget, blur: int = 36, y: int = 8, alpha: int = 55):
    from PyQt5.QtWidgets import QGraphicsDropShadowEffect

    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, y)
    effect.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(effect)
    return effect
