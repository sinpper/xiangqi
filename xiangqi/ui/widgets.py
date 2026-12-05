"""自绘控件：标题栏、开关、棋盘、玩家卡片、浮层提示。"""
from __future__ import annotations

import math
from typing import Callable, Optional, Set, Tuple

from PyQt5.QtCore import (
    QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize,
    Qt, QTimer, QVariantAnimation, pyqtProperty, pyqtSignal,
)
from PyQt5.QtGui import (
    QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath,
    QPen, QPixmap, QPolygonF, QRadialGradient,
)
from PyQt5.QtWidgets import (
    QAbstractButton, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ..constants import (
    ADVISOR, BLACK, CANNON, ELEPHANT, HORSE, KING, PAWN, RED, ROOK, sq,
)
from .theme import (
    ACCENT, ACCENT_SOFT, BG, BOARD_BOTTOM, BOARD_TOP, BORDER, CARD, GOLD,
    GRID, GRID_SOFT, MUTED, RED as THEME_RED, SUBTEXT, TEXT, chess_font,
    ui_font,
)

PIECE_CHAR = {
    (RED, KING): "帅", (RED, ADVISOR): "仕", (RED, ELEPHANT): "相",
    (RED, HORSE): "马", (RED, ROOK): "车", (RED, CANNON): "炮", (RED, PAWN): "兵",
    (BLACK, KING): "将", (BLACK, ADVISOR): "士", (BLACK, ELEPHANT): "象",
    (BLACK, HORSE): "马", (BLACK, ROOK): "车", (BLACK, CANNON): "炮", (BLACK, PAWN): "卒",
}
CN_NUMS = "一二三四五六七八九"


def piece_side(piece: int) -> int:
    return RED if piece > 0 else BLACK


def fade_in_widget(
    widget: QWidget,
    duration: int = 180,
    delay: int = 0,
    start: float = 0.0,
) -> Optional[QPropertyAnimation]:
    """给控件做一次淡入；动画结束后移除透明度效果，避免长期影响绘制。"""
    if widget is None or not widget.isVisible() or widget.graphicsEffect() is not None:
        return None
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(max(0.0, min(1.0, start)))
    widget.setGraphicsEffect(effect)
    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(max(80, min(320, int(duration))))
    anim.setStartValue(effect.opacity())
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)

    def cleanup():
        if widget.graphicsEffect() is effect:
            widget.setGraphicsEffect(None)
        anim.deleteLater()

    def begin():
        if not widget.isVisible():
            cleanup()
            return
        anim.start()

    anim.finished.connect(cleanup)
    if delay > 0:
        QTimer.singleShot(int(delay), begin)
    else:
        begin()
    return anim


class WindowButton(QAbstractButton):
    """Windows 11 风格的最小化 / 最大化 / 关闭按钮。"""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setFixedSize(46, 32)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setFocusPolicy(Qt.NoFocus)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect())
        if self.underMouse():
            color = QColor("#C42B1C") if self.kind == "close" else QColor(0, 0, 0, 18)
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(rect.adjusted(2, 1, -2, -1), 6, 6)
        icon_color = QColor("#FFFFFF") if (self.underMouse() and self.kind == "close") else QColor("#3A3A3A")
        p.setPen(QPen(icon_color, 1.4))
        cx, cy = rect.center().x(), rect.center().y()
        if self.kind == "minimize":
            p.drawLine(QPointF(cx - 5, cy + 5), QPointF(cx + 5, cy + 5))
        elif self.kind == "maximize":
            maximized = bool(self.window().property("maximized"))
            if maximized:
                p.drawRect(QRectF(cx - 4, cy - 6, 8, 8))
                p.drawRect(QRectF(cx - 6, cy - 4, 8, 8))
            else:
                p.drawRect(QRectF(cx - 5, cy - 5, 10, 10))
        elif self.kind == "close":
            p.drawLine(QPointF(cx - 5, cy - 5), QPointF(cx + 5, cy + 5))
            p.drawLine(QPointF(cx + 5, cy - 5), QPointF(cx - 5, cy + 5))


class TitleBar(QWidget):
    minimize_clicked = pyqtSignal()
    maximize_clicked = pyqtSignal()
    close_clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(46)
        self._drag_offset: Optional[QPoint] = None
        self._title = "中国象棋"
        self._subtitle = "人机对弈"

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 8, 0)
        layout.setSpacing(9)

        self.icon = QLabel(self)
        self.icon.setFixedSize(24, 24)
        self.icon.setScaledContents(True)
        layout.addWidget(self.icon)

        self.title_label = QLabel(self._title, self)
        self.title_label.setObjectName("Title")
        layout.addWidget(self.title_label)

        self.subtitle_label = QLabel(self._subtitle, self)
        self.subtitle_label.setObjectName("Muted")
        self.subtitle_label.setContentsMargins(2, 2, 0, 0)
        layout.addWidget(self.subtitle_label)

        layout.addStretch(1)

        self.min_btn = WindowButton("minimize", self)
        self.max_btn = WindowButton("maximize", self)
        self.close_btn = WindowButton("close", self)
        self.min_btn.clicked.connect(self.minimize_clicked)
        self.max_btn.clicked.connect(self.maximize_clicked)
        self.close_btn.clicked.connect(self.close_clicked)
        for button in (self.min_btn, self.max_btn, self.close_btn):
            layout.addWidget(button)
            button.setAttribute(Qt.WA_TransparentForMouseEvents, False)

        for label in (self.icon, self.title_label, self.subtitle_label):
            label.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_icon(self, pixmap: QPixmap):
        self.icon.setPixmap(pixmap)

    def set_title(self, title: str, subtitle: str = ""):
        self._title = title
        self._subtitle = subtitle
        self.title_label.setText(title)
        self.subtitle_label.setText(subtitle)
        self.subtitle_label.setVisible(bool(subtitle))

    def set_maximized(self, value: bool):
        self.setProperty("maximized", value)
        self.window().setProperty("maximized", value)
        self.max_btn.setProperty("maximized", value)
        self.max_btn.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            window = self.window()
            if not window.isMaximized() and not window.isFullScreen():
                self._drag_offset = event.globalPos() - window.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            window = self.window()
            if not window.isMaximized() and not window.isFullScreen():
                window.move(event.globalPos() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.maximize_clicked.emit()
        super().mouseDoubleClickEvent(event)


class ResizeHandle(QWidget):
    """无边框窗口的边缘缩放手柄。"""

    LEFT, RIGHT, TOP, BOTTOM = 1, 2, 4, 8

    def __init__(self, parent, edges: int):
        super().__init__(parent)
        self.edges = edges
        self._start_geo: Optional[QRect] = None
        self._start_pos: Optional[QPoint] = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setMouseTracking(True)
        if edges in (self.LEFT | self.TOP, self.RIGHT | self.BOTTOM):
            self.setCursor(Qt.SizeFDiagCursor)
        elif edges in (self.RIGHT | self.TOP, self.LEFT | self.BOTTOM):
            self.setCursor(Qt.SizeBDiagCursor)
        elif edges & (self.LEFT | self.RIGHT):
            self.setCursor(Qt.SizeHorCursor)
        else:
            self.setCursor(Qt.SizeVerCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._start_geo = self.window().geometry()
            self._start_pos = event.globalPos()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._start_geo is None or self._start_pos is None:
            return
        delta = event.globalPos() - self._start_pos
        geo = QRect(self._start_geo)
        min_w, min_h = self.window().minimumWidth(), self.window().minimumHeight()
        if self.edges & self.LEFT:
            new_left = min(geo.left() + delta.x(), geo.right() - min_w)
            geo.setLeft(new_left)
        if self.edges & self.RIGHT:
            geo.setRight(max(geo.left() + min_w, geo.right() + delta.x()))
        if self.edges & self.TOP:
            new_top = min(geo.top() + delta.y(), geo.bottom() - min_h)
            geo.setTop(new_top)
        if self.edges & self.BOTTOM:
            geo.setBottom(max(geo.top() + min_h, geo.bottom() + delta.y()))
        self.window().setGeometry(geo)

    def mouseReleaseEvent(self, event):
        self._start_geo = None
        self._start_pos = None
        super().mouseReleaseEvent(event)


class ToggleSwitch(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self._offset = 0.0
        self._anim = QPropertyAnimation(self, b"knob_offset", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def _animate(self, checked: bool):
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def get_knob_offset(self) -> float:
        return self._offset

    def set_knob_offset(self, value: float):
        self._offset = float(value)
        self.update()

    knob_offset = pyqtProperty(float, fget=get_knob_offset, fset=set_knob_offset)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(0, 1, 44, 22)
        enabled = self.isEnabled()
        if self.isChecked():
            track = QColor(ACCENT if enabled else "#A9C6E4")
        else:
            track = QColor("#C9C9C9" if enabled else "#E2E2E2")
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(rect, 11, 11)
        knob_x = 3 + self._offset * 20
        p.setBrush(QColor(0, 0, 0, 28))
        p.drawEllipse(QRectF(knob_x + 0.5, 4.5, 18, 18))
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(knob_x, 3, 18, 18))


class BusySpinner(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(18, 18)
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(70)
        self._timer.timeout.connect(self._tick)
        self.hide()

    def _tick(self):
        self._angle = (self._angle + 45) % 360
        self.update()

    def start(self):
        self.show()
        self._timer.start()

    def stop(self):
        self._timer.stop()
        self.hide()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        center = QPointF(9, 9)
        for i in range(8):
            angle = math.radians(self._angle + i * 45)
            x = center.x() + math.cos(angle) * 6.2
            y = center.y() + math.sin(angle) * 6.2
            alpha = 35 + int(210 * (i / 7))
            color = QColor(ACCENT)
            color.setAlpha(alpha)
            p.setBrush(color)
            p.drawEllipse(QPointF(x, y), 1.7, 1.7)


class Avatar(QWidget):
    def __init__(self, side: int = RED, parent=None):
        super().__init__(parent)
        self.setFixedSize(40, 40)
        self.side = side

    def set_side(self, side: int):
        self.side = side
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(1, 1, 38, 38)
        if self.side == RED:
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0, QColor("#D2544A"))
            grad.setColorAt(1, QColor("#9C2822"))
        else:
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0, QColor("#555555"))
            grad.setColorAt(1, QColor("#222222"))
        p.setPen(QPen(QColor(255, 255, 255, 90), 1))
        p.setBrush(grad)
        p.drawEllipse(rect)
        font = chess_font(13, QFont.Bold)
        p.setFont(font)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(rect, Qt.AlignCenter, "帅" if self.side == RED else "将")


class PlayerRow(QFrame):
    def __init__(self, name: str, subtitle: str, side: int = RED, parent=None):
        super().__init__(parent)
        self.setObjectName("PlayerCard")
        self.setProperty("active", "false")
        self.setFixedHeight(66)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(11, 9, 12, 9)
        layout.setSpacing(11)
        self.avatar = Avatar(side, self)
        layout.addWidget(self.avatar)
        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self.name_label = QLabel(name, self)
        self.name_label.setFont(ui_font(10, QFont.DemiBold))
        self.sub_label = QLabel(subtitle, self)
        self.sub_label.setObjectName("Sub")
        text_col.addWidget(self.name_label)
        text_col.addWidget(self.sub_label)
        layout.addLayout(text_col, 1)
        self.badge = QLabel("", self)
        self.badge.setObjectName("Badge")
        self.badge.setAlignment(Qt.AlignCenter)
        self.badge.hide()
        layout.addWidget(self.badge, 0, Qt.AlignTop)

    def set_side(self, side: int):
        self.avatar.set_side(side)

    def set_name(self, name: str):
        self.name_label.setText(name)

    def set_subtitle(self, text: str):
        self.sub_label.setText(text)

    def set_badge(self, text: str = "", kind: str = "Badge"):
        if not text:
            self.badge.hide()
            return
        self.badge.setObjectName(kind)
        self.badge.setText(text)
        self.badge.style().unpolish(self.badge)
        self.badge.style().polish(self.badge)
        self.badge.show()

    def set_active(self, active: bool):
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()


class BoardWidget(QWidget):
    move_requested = pyqtSignal(int, int)
    selection_changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(440, 500)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.game = None
        self.orientation = RED
        self.interactive = False
        self.show_hints = True
        self.show_last_move = True
        self.selected: Optional[int] = None
        self.targets: Set[int] = set()
        self.hover_sq: Optional[int] = None
        self._hint: Optional[Tuple[int, int]] = None
        self._x0 = 0.0
        self._y0 = 0.0
        self._cell = 60.0
        self._frame = 18.0
        self.animations_enabled = True
        self._move_anim: Optional[QVariantAnimation] = None
        self._anim_data: Optional[dict] = None
        self._anim_progress = 0.0
        self._anim_callback: Optional[Callable[[], None]] = None

    # ---------- state ----------
    def set_game(self, game):
        if game is not self.game:
            self.stop_move_animation()
        self.game = game
        self.clear_selection()
        self._hint = None
        self.update()

    def set_animations_enabled(self, value: bool):
        self.animations_enabled = bool(value)
        if not self.animations_enabled:
            self.stop_move_animation()

    def set_orientation(self, side: int):
        if self.orientation != side:
            self.orientation = side
            self.clear_selection()
            self.update()

    def set_interactive(self, value: bool):
        self.interactive = value
        if not value:
            self.clear_selection()
        self.update()

    def set_show_hints(self, value: bool):
        self.show_hints = value
        self.update()

    def set_show_last_move(self, value: bool):
        self.show_last_move = value
        self.update()

    def show_hint(self, move: Optional[Tuple[int, int]]):
        self._hint = move
        self.update()

    def clear_hint(self):
        self._hint = None
        self.update()

    def clear_selection(self):
        changed = self.selected is not None
        self.selected = None
        self.targets = set()
        if changed:
            self.selection_changed.emit(False)
        self.update()

    # ---------- move animation ----------
    def is_animating(self) -> bool:
        return self._move_anim is not None

    def animate_move(
        self,
        record,
        duration: int = 180,
        on_finished: Optional[Callable[[], None]] = None,
    ) -> bool:
        """在棋盘上播放一手的移动轨迹；返回是否真正启动动画。"""
        if record is None or self.game is None or not self.animations_enabled:
            return False
        if not self.isVisible() or self.width() < 100 or self.height() < 100:
            return False
        frm = int(getattr(record, "frm", -1))
        to = int(getattr(record, "to", -1))
        if not (0 <= frm < 90 and 0 <= to < 90) or frm == to:
            return False
        piece = int(getattr(record, "piece", 0) or 0)
        if not piece:
            piece = int(self.game.board.squares[to] or 0)
        if not piece:
            return False
        captured = int(getattr(record, "captured", 0) or 0)
        self.stop_move_animation()
        self.clear_selection()
        self._anim_progress = 0.0
        self._anim_data = {
            "frm": frm,
            "to": to,
            "piece": piece,
            "captured": captured,
            "start": self._square_center(frm),
            "end": self._square_center(to),
        }
        self._anim_callback = on_finished
        anim = QVariantAnimation(self)
        anim.setDuration(max(100, min(300, int(duration))))
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.InOutCubic)
        anim.valueChanged.connect(self._on_move_anim_value)
        anim.finished.connect(self._finish_move_animation)
        self._move_anim = anim
        anim.start()
        self.update()
        return True

    def stop_move_animation(self):
        anim = self._move_anim
        self._move_anim = None
        self._anim_data = None
        self._anim_callback = None
        self._anim_progress = 0.0
        if anim is not None:
            try:
                anim.finished.disconnect()
            except TypeError:
                pass
            anim.stop()
            anim.deleteLater()
        self.update()

    def _on_move_anim_value(self, value):
        try:
            self._anim_progress = float(value)
        except (TypeError, ValueError):
            self._anim_progress = 0.0
        self.update()

    def _finish_move_animation(self):
        callback = self._anim_callback
        anim = self._move_anim
        self._move_anim = None
        self._anim_callback = None
        self._anim_progress = 1.0
        self._anim_data = None
        if anim is not None:
            anim.deleteLater()
        self.update()
        if callback is not None:
            QTimer.singleShot(0, callback)

    def _anim_point(self, t: float) -> QPointF:
        data = self._anim_data
        if data is None:
            return QPointF()
        start = data["start"]
        end = data["end"]
        # 轻微的抛物线抬升，让轨迹不显得生硬
        lift = math.sin(math.pi * max(0.0, min(1.0, t))) * self._cell * 0.08
        return QPointF(
            start.x() + (end.x() - start.x()) * t,
            start.y() + (end.y() - start.y()) * t - lift,
        )

    # ---------- geometry ----------
    def _metrics(self):
        w, h = self.width(), self.height()
        pad = 10.0
        self._frame = max(17.0, min(w, h) * 0.030)
        avail_w = max(10.0, w - 2 * pad - 2 * self._frame)
        avail_h = max(10.0, h - 2 * pad - 2 * self._frame)
        cell = min(avail_w / 8.0, avail_h / 9.0)
        self._cell = cell
        bw, bh = cell * 8, cell * 9
        self._x0 = (w - bw) / 2.0
        self._y0 = (h - bh) / 2.0
        return self._x0, self._y0, cell

    def _point(self, row: int, col: int) -> QPointF:
        return QPointF(self._x0 + col * self._cell, self._y0 + row * self._cell)

    def _view(self, row: int, col: int) -> Tuple[int, int]:
        if self.orientation == RED:
            return row, col
        return 9 - row, 8 - col

    def _square_center(self, index: int) -> QPointF:
        row, col = divmod(index, 9)
        vr, vc = self._view(row, col)
        return self._point(vr, vc)

    def _square_at(self, pos: QPoint) -> Optional[int]:
        if self._cell <= 1:
            return None
        col = round((pos.x() - self._x0) / self._cell)
        row = round((pos.y() - self._y0) / self._cell)
        if not (0 <= col <= 8 and 0 <= row <= 9):
            return None
        if abs(pos.x() - (self._x0 + col * self._cell)) > self._cell * 0.56:
            return None
        if abs(pos.y() - (self._y0 + row * self._cell)) > self._cell * 0.56:
            return None
        vr, vc = row, col
        if self.orientation == RED:
            real_row, real_col = vr, vc
        else:
            real_row, real_col = 9 - vr, 8 - vc
        return sq(real_row, real_col)

    # ---------- painting ----------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        self._metrics()
        cell = self._cell
        x0, y0 = self._x0, self._y0
        bw, bh = cell * 8, cell * 9
        frame = self._frame

        bg = QRectF(x0 - frame, y0 - frame, bw + 2 * frame, bh + 2 * frame)
        # 柔和投影
        p.setPen(Qt.NoPen)
        for i, alpha in enumerate((10, 8, 6, 4)):
            p.setBrush(QColor(76, 58, 35, alpha))
            p.drawRoundedRect(
                bg.translated(0, 3 + i).adjusted(-i, -i, i, i), 14 + i, 14 + i
            )
        gradient = QLinearGradient(bg.topLeft(), bg.bottomRight())
        gradient.setColorAt(0.0, QColor(BOARD_TOP))
        gradient.setColorAt(0.55, QColor("#FAF0DD"))
        gradient.setColorAt(1.0, QColor(BOARD_BOTTOM))
        p.setBrush(gradient)
        p.setPen(QPen(QColor("#DCC6A2"), 1.2))
        p.drawRoundedRect(bg, 14, 14)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 140), 1))
        p.drawRoundedRect(bg.adjusted(2, 2, -2, -2), 12, 12)

        if self.game is None:
            p.setFont(ui_font(12, QFont.DemiBold))
            p.setPen(QColor(SUBTEXT))
            p.drawText(self.rect(), Qt.AlignCenter, "点击「新对局」开始")
            return

        self._draw_grid(p, x0, y0, cell)
        self._draw_coordinates(p, x0, y0, cell, frame)
        self._draw_marks(p, x0, y0, cell)
        self._draw_river(p, x0, y0, cell)
        self._draw_last_move(p)
        self._draw_pieces(p)
        self._draw_move_animation(p)

        if self.selected is not None:
            self._draw_selection(p)
        if self.show_hints and self.targets:
            self._draw_targets(p)
        if self._hint is not None:
            self._draw_hint(p, self._hint)
        self._draw_check(p)

    def _draw_grid(self, p: QPainter, x0: float, y0: float, c: float):
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(GRID), 1.15))
        for r in range(10):
            p.drawLine(QPointF(x0, y0 + r * c), QPointF(x0 + 8 * c, y0 + r * c))
        for col in (0, 8):
            p.drawLine(QPointF(x0 + col * c, y0), QPointF(x0 + col * c, y0 + 9 * c))
        for col in range(1, 8):
            p.drawLine(QPointF(x0 + col * c, y0), QPointF(x0 + col * c, y0 + 4 * c))
            p.drawLine(QPointF(x0 + col * c, y0 + 5 * c), QPointF(x0 + col * c, y0 + 9 * c))
        # 九宫斜线
        for top in (0, 7):
            p.drawLine(
                QPointF(x0 + 3 * c, y0 + top * c),
                QPointF(x0 + 5 * c, y0 + (top + 2) * c),
            )
            p.drawLine(
                QPointF(x0 + 5 * c, y0 + top * c),
                QPointF(x0 + 3 * c, y0 + (top + 2) * c),
            )
        p.setPen(QPen(QColor("#A98758"), max(1.8, c * 0.045)))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(x0, y0, 8 * c, 9 * c))

    def _draw_coordinates(self, p, x0, y0, c, frame):
        font = ui_font(8)
        font.setPixelSize(max(9, int(c * 0.26)))
        p.setFont(font)
        p.setPen(QColor(146, 116, 77, 200))
        bottom_side = self.orientation
        for i in range(9):
            col = i if self.orientation == RED else 8 - i
            if bottom_side == RED:
                bottom_text = CN_NUMS[8 - col]
                top_text = str(col + 1)
            else:
                bottom_text = str(col + 1)
                top_text = CN_NUMS[8 - col]
            p.drawText(
                QRectF(x0 + i * c - c / 2, y0 + 9 * c + 1, c, frame - 2),
                Qt.AlignCenter, bottom_text,
            )
            p.drawText(
                QRectF(x0 + i * c - c / 2, y0 - frame + 1, c, frame - 2),
                Qt.AlignCenter, top_text,
            )

    def _draw_marks(self, p, x0, y0, c):
        p.setPen(QPen(QColor(GRID), max(1.0, c * 0.022)))
        points = [(2, 1), (2, 7), (7, 1), (7, 7)]
        points += [(3, col) for col in (0, 2, 4, 6, 8)]
        points += [(6, col) for col in (0, 2, 4, 6, 8)]
        d = c * 0.085
        length = c * 0.15
        for row, col in points:
            cx, cy = x0 + col * c, y0 + row * c
            for dx in (-1, 1):
                if not 0 <= col + dx <= 8:
                    continue
                for dy in (-1, 1):
                    x, y = cx + dx * d, cy + dy * d
                    p.drawLine(QPointF(x, y), QPointF(x + dx * length, y))
                    p.drawLine(QPointF(x, y), QPointF(x, y + dy * length))

    def _draw_river(self, p, x0, y0, c):
        font = chess_font(10, QFont.Normal)
        font.setPixelSize(max(10, int(c * 0.34)))
        p.setFont(font)
        p.setPen(QColor(132, 97, 58, 210))
        p.drawText(
            QRectF(x0 + 0.7 * c, y0 + 4 * c, 2.8 * c, c),
            Qt.AlignCenter, "楚 河",
        )
        p.drawText(
            QRectF(x0 + 4.5 * c, y0 + 4 * c, 2.8 * c, c),
            Qt.AlignCenter, "汉 界",
        )

    def _draw_last_move(self, p: QPainter):
        if not self.show_last_move or self.game is None or not self.game.last_move:
            return
        p.setPen(QPen(QColor(221, 154, 55, 150), 1.5))
        p.setBrush(QColor(238, 174, 74, 42))
        for index in self.game.last_move:
            center = self._square_center(index)
            rect = QRectF(
                center.x() - self._cell * 0.46, center.y() - self._cell * 0.46,
                self._cell * 0.92, self._cell * 0.92,
            )
            p.drawRoundedRect(rect, self._cell * 0.18, self._cell * 0.18)

    def _draw_pieces(self, p: QPainter):
        board = self.game.board
        selected_piece = board.squares[self.selected] if self.selected is not None else None
        anim = self._anim_data
        for index, piece in enumerate(board.squares):
            if piece == 0 or index == self.selected:
                continue
            if anim is not None and index == anim["to"] and piece == anim["piece"]:
                continue
            center = self._square_center(index)
            self._draw_piece(p, center.x(), center.y(), piece)
        if selected_piece:
            center = self._square_center(self.selected)
            self._draw_piece(p, center.x(), center.y(), selected_piece, selected=True)

    def _draw_move_animation(self, p: QPainter):
        data = self._anim_data
        if data is None:
            return
        t = max(0.0, min(1.0, self._anim_progress))
        cell = self._cell
        start: QPointF = data["start"]
        end: QPointF = data["end"]

        # 轨迹残影：越靠近棋子越清晰
        p.setPen(QPen(QColor(0, 103, 192, 42), max(1.2, cell * 0.022), Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawLine(start, self._anim_point(t))
        p.setPen(Qt.NoPen)
        for i in range(1, 6):
            tt = t - i * 0.055
            if tt <= 0.0:
                break
            pos = self._anim_point(tt)
            alpha = int(62 * (1.0 - i / 7.0) * (0.45 + 0.55 * t))
            radius = cell * (0.075 - i * 0.007)
            p.setBrush(QColor(0, 103, 192, max(8, alpha)))
            p.drawEllipse(pos, max(1.5, radius), max(1.5, radius))

        # 被吃棋子：在终点淡出并缩小
        captured = data.get("captured") or 0
        if captured:
            fade = min(1.0, t / 0.62)
            self._draw_piece(
                p, end.x(), end.y(), captured,
                scale=1.0 - 0.22 * fade, opacity=1.0 - fade,
            )

        # 正在移动的棋子：轻微放大 + 路径末端的落点阴影
        pos = self._anim_point(t)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(70, 50, 28, 34))
        p.drawEllipse(QPointF(pos.x(), pos.y() + cell * 0.10), cell * 0.31, cell * 0.13)
        scale = 1.0 + math.sin(math.pi * t) * 0.065
        self._draw_piece(p, pos.x(), pos.y(), data["piece"], scale=scale)

    def _draw_piece(
        self, p: QPainter, cx: float, cy: float, piece: int,
        selected: bool = False, scale: float = 1.0, opacity: float = 1.0,
    ):
        c = self._cell
        r = c * 0.40
        side = piece_side(piece)
        p.save()
        if opacity < 1.0:
            p.setOpacity(max(0.0, opacity))
        p.translate(cx, cy)
        if scale != 1.0:
            p.scale(scale, scale)
        # 阴影
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(74, 52, 28, 45))
        p.drawEllipse(QPointF(0, 2.5), r * 1.0, r * 1.0)
        grad = QRadialGradient(QPointF(-r * 0.32, -r * 0.38), r * 1.55)
        grad.setColorAt(0.0, QColor("#FFFEF8"))
        grad.setColorAt(0.55, QColor("#FBF1DC"))
        grad.setColorAt(1.0, QColor("#EAD2A8"))
        p.setBrush(grad)
        p.setPen(QPen(QColor("#B08A5A"), max(1.5, c * 0.030)))
        p.drawEllipse(QPointF(0, 0), r, r)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#D3B582"), max(1.0, c * 0.018)))
        p.drawEllipse(QPointF(0, 0), r * 0.82, r * 0.82)
        font = chess_font(10, QFont.Bold)
        font.setPixelSize(max(12, int(c * 0.46)))
        p.setFont(font)
        p.setPen(QColor("#B8322A") if side == RED else QColor("#202020"))
        p.drawText(QRectF(-r, -r * 1.02, 2 * r, 2 * r), Qt.AlignCenter, PIECE_CHAR[(side, abs(piece))])
        if selected:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(0, 103, 192, 70), max(5.0, c * 0.10)))
            p.drawEllipse(QPointF(0, 0), r * 1.08, r * 1.08)
            p.setPen(QPen(QColor(ACCENT), max(2.0, c * 0.040)))
            p.drawEllipse(QPointF(0, 0), r * 1.03, r * 1.03)
        p.restore()

    def _draw_selection(self, p: QPainter):
        center = self._square_center(self.selected)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 103, 192, 55), max(7.0, self._cell * 0.14)))
        p.drawEllipse(center, self._cell * 0.50, self._cell * 0.50)

    def _draw_targets(self, p: QPainter):
        board = self.game.board
        for index in self.targets:
            center = self._square_center(index)
            if board.squares[index]:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(0, 103, 192, 210), max(2.0, self._cell * 0.045)))
                p.drawEllipse(center, self._cell * 0.46, self._cell * 0.46)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 103, 192, 150))
                p.drawEllipse(center, self._cell * 0.105, self._cell * 0.105)
                p.setBrush(QColor(0, 103, 192, 40))
                p.drawEllipse(center, self._cell * 0.18, self._cell * 0.18)

    def _draw_hint(self, p: QPainter, move):
        if not move:
            return
        start = self._square_center(move[0])
        end = self._square_center(move[1])
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 103, 192, 70), max(7, self._cell * 0.13)))
        p.drawEllipse(start, self._cell * 0.44, self._cell * 0.44)
        p.setPen(QPen(QColor(0, 103, 192, 220), max(2.0, self._cell * 0.04), Qt.DashLine))
        p.drawLine(start, end)
        p.setPen(QPen(QColor(0, 103, 192, 230), max(2.0, self._cell * 0.04)))
        p.setBrush(QColor(0, 103, 192, 230))
        angle = math.atan2(end.y() - start.y(), end.x() - start.x())
        length = self._cell * 0.20
        tip = end
        left = QPointF(
            tip.x() - length * math.cos(angle - 0.5), tip.y() - length * math.sin(angle - 0.5)
        )
        right = QPointF(
            tip.x() - length * math.cos(angle + 0.5), tip.y() - length * math.sin(angle + 0.5)
        )
        p.drawPolygon(QPolygonF([tip, left, right]))

    def _draw_check(self, p: QPainter):
        board = self.game.board
        if not board.in_check():
            return
        king = board.king_sq(board.side)
        if king is None:
            return
        center = self._square_center(king)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(196, 43, 28, 55), max(8.0, self._cell * 0.16)))
        p.drawEllipse(center, self._cell * 0.52, self._cell * 0.52)
        p.setPen(QPen(QColor(196, 43, 28, 230), max(2.2, self._cell * 0.045)))
        p.drawEllipse(center, self._cell * 0.49, self._cell * 0.49)

    # ---------- interaction ----------
    def mousePressEvent(self, event):
        if self.is_animating():
            return
        if event.button() != Qt.LeftButton or not self.interactive or self.game is None:
            return super().mousePressEvent(event)
        if self.game.is_over:
            return super().mousePressEvent(event)
        index = self._square_at(event.pos())
        if index is None:
            self.clear_selection()
            return
        board = self.game.board
        piece = board.squares[index]
        if self.selected is None:
            if piece and piece_side(piece) == board.side:
                self._select(index)
            return
        if index == self.selected:
            self.clear_selection()
            return
        if index in self.targets:
            frm = self.selected
            self.selected = None
            self.targets = set()
            self.selection_changed.emit(False)
            self.update()
            self.move_requested.emit(frm, index)
            return
        if piece and piece_side(piece) == board.side:
            self._select(index)
        else:
            self.clear_selection()

    def _select(self, index: int):
        board = self.game.board
        moves = [m for m in board.legal_moves() if m[0] == index]
        self.selected = index
        self.targets = {m[1] for m in moves}
        self.selection_changed.emit(True)
        self.update()

    def mouseMoveEvent(self, event):
        if self.is_animating():
            self.setCursor(Qt.ArrowCursor)
            return
        index = self._square_at(event.pos())
        if index != self.hover_sq:
            self.hover_sq = index
            self.update()
        if not self.interactive or self.game is None or self.game.is_over:
            self.setCursor(Qt.ArrowCursor)
            return
        board = self.game.board
        piece = board.squares[index] if index is not None else 0
        if (index is not None and index in self.targets) or (
            piece and piece_side(piece) == board.side
        ):
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    def leaveEvent(self, event):
        if self.hover_sq is not None:
            self.hover_sq = None
            self.update()
        self.setCursor(Qt.ArrowCursor)
        super().leaveEvent(event)

    def sizeHint(self) -> QSize:
        return QSize(600, 675)


class Toast(QWidget):
    """底部居中的半透明提示条。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._label = QLabel(self)
        self._label.setStyleSheet("color: white; background: transparent; font-size: 9.5pt;")
        self._label.setAlignment(Qt.AlignCenter)
        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity)
        self._anim = QPropertyAnimation(self._opacity, b"opacity", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text: str, duration: int = 2200):
        self._timer.stop()
        self._hide_timer.stop()
        self._label.setText(text)
        metrics = QFontMetrics(self._label.font())
        width = min(max(160, metrics.horizontalAdvance(text) + 42), self.parent().width() - 40)
        self.setFixedSize(width, 38)
        self._label.setGeometry(0, 0, width, 38)
        self.reposition()
        self.show()
        self.raise_()
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._timer.start(duration)

    def reposition(self):
        if self.parent() is not None:
            self.move(
                (self.parent().width() - self.width()) // 2,
                self.parent().height() - self.height() - 24,
            )

    def _fade_out(self):
        self._anim.stop()
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.start()
        self._hide_timer.start(200)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(255, 255, 255, 24), 1))
        p.setBrush(QColor(32, 32, 32, 236))
        p.drawRoundedRect(rect, 10, 10)
