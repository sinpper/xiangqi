"""触屏棋盘：自绘棋盘、棋子、选中/提示、落子轨迹动画。"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from kivy.animation import Animation
from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Ellipse, Line, PopMatrix, PushMatrix, Rectangle, RoundedRectangle, Translate, Triangle
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, DictProperty, ListProperty, NumericProperty, ObjectProperty
from kivy.uix.widget import Widget

from xiangqi.board import Board
from xiangqi.constants import (
    ADVISOR, BLACK, CANNON, ELEPHANT, HORSE, KING, PAWN, RED, ROOK,
    sq,
)
from . import theme

PIECE_CHARS = {
    RED: {KING: "帅", ADVISOR: "仕", ELEPHANT: "相", HORSE: "马",
          ROOK: "车", CANNON: "炮", PAWN: "兵"},
    BLACK: {KING: "将", ADVISOR: "士", ELEPHANT: "象", HORSE: "马",
            ROOK: "车", CANNON: "炮", PAWN: "卒"},
}


def piece_side(piece: int) -> int:
    return RED if piece > 0 else BLACK


class BoardView(Widget):
    game = ObjectProperty(None, allownone=True)
    orientation = NumericProperty(RED)
    interactive = BooleanProperty(False)
    show_hints = BooleanProperty(True)
    show_last_move = BooleanProperty(True)
    last_move = ObjectProperty(None, allownone=True)
    selected = NumericProperty(-1)
    targets = ListProperty([])
    hint = ListProperty([])
    animating = BooleanProperty(False)
    anim_progress = NumericProperty(0.0)
    anim_data = DictProperty({})
    move_callback = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._cell = dp(36)
        self._ox = 0
        self._oy = 0
        self.bind(pos=self._on_layout, size=self._on_layout,
                  game=self._on_game, orientation=lambda *_: self.redraw(),
                  selected=lambda *_: self.redraw(), targets=lambda *_: self.redraw(),
                  hint=lambda *_: self.redraw(), anim_progress=lambda *_: self.redraw(),
                  show_hints=lambda *_: self.redraw(),
                  show_last_move=lambda *_: self.redraw())

    # ------------------------------------------------------------------ 布局
    def _on_layout(self, *_):
        self.redraw()

    def _layout(self):
        w, h = self.size
        cell = min(w / 9.45, h / 10.45)
        cell = max(cell, 1)
        board_w = cell * 8
        board_h = cell * 9
        ox = (w - board_w) / 2
        oy = (h - board_h) / 2
        self._cell, self._ox, self._oy = cell, ox, oy
        return cell, ox, oy

    def _center(self, index: int) -> Tuple[float, float]:
        row, col = divmod(index, 9)
        if self.orientation == BLACK:
            row, col = 9 - row, 8 - col
        return self._ox + col * self._cell, self._oy + (9 - row) * self._cell

    def _index_at(self, x: float, y: float) -> int:
        cell = self._cell
        if cell <= 0:
            return -1
        col = round((x - self._ox) / cell)
        row = 9 - round((y - self._oy) / cell)
        if not (0 <= row <= 9 and 0 <= col <= 8):
            return -1
        cx = self._ox + col * cell
        cy = self._oy + (9 - row) * cell
        if abs(cx - x) > cell * 0.52 or abs(cy - y) > cell * 0.52:
            return -1
        if self.orientation == BLACK:
            row, col = 9 - row, 8 - col
        return row * 9 + col

    # ------------------------------------------------------------------ 游戏
    def _on_game(self, *_):
        self.selected = -1
        self.targets = []
        self.hint = []
        self.stop_animation(notify=False)
        self.redraw()

    def set_game(self, game: Optional[Board], orientation: int = RED,
                 last_move=None):
        self.orientation = orientation
        self.last_move = last_move
        self.game = game
        self.selected = -1
        self.targets = []
        self.hint = []
        self.stop_animation(notify=False)
        self.redraw()

    def clear_selection(self):
        self.selected = -1
        self.targets = []
        self.hint = []
        self.redraw()

    def show_hint_move(self, frm: int, to: int):
        self.hint = [frm, to]
        self.redraw()

    def _legal_targets(self, frm: int) -> List[int]:
        if not self.game:
            return []
        return [m[1] for m in self.game.legal_moves() if m[0] == frm]

    # ------------------------------------------------------------------ 触摸
    def on_touch_down(self, touch):
        if not self.interactive or self.animating or not self.game:
            return False
        if not self.collide_point(*touch.pos):
            return False
        index = self._index_at(*self.to_local(touch.x, touch.y))
        if index < 0:
            self.clear_selection()
            return True
        if self.selected >= 0 and index in self.targets:
            frm, to = self.selected, index
            self.clear_selection()
            if self.move_callback:
                self.move_callback(frm, to)
            return True
        piece = self.game.squares[index]
        if piece and piece_side(piece) == self.game.side:
            self.selected = index
            # 即使关闭“落点提示”，也必须计算合法目标，否则无法走子。
            self.targets = self._legal_targets(index)
            self.hint = []
            self.redraw()
        else:
            self.clear_selection()
        return True

    # ------------------------------------------------------------------ 动画
    def animate_move(self, record, duration: float = 0.18,
                     on_done=None, enabled: bool = True) -> bool:
        if not enabled or record is None:
            if on_done:
                on_done()
            return False
        duration = max(0.1, min(0.3, float(duration)))
        self.stop_animation(notify=False)
        self.anim_data = {
            "frm": record.frm, "to": record.to, "piece": record.piece,
            "captured": record.captured,
        }
        self.anim_progress = 0.0
        self.animating = True
        self.selected = -1
        self.targets = []
        self.hint = []
        anim = Animation(anim_progress=1.0, d=duration, t="in_out_cubic")
        anim.bind(on_complete=lambda *_: self._finish_animation(on_done))
        anim.start(self)
        self._move_anim = anim
        return True

    def _finish_animation(self, on_done=None):
        self.animating = False
        self.anim_data = {}
        self.anim_progress = 0.0
        self._move_anim = None
        self.redraw()
        if on_done:
            on_done()

    def stop_animation(self, notify: bool = False):
        anim = getattr(self, "_move_anim", None)
        if anim is not None:
            anim.cancel(self)
        self._move_anim = None
        self.animating = False
        self.anim_data = {}
        self.anim_progress = 0.0
        self.redraw()

    def _anim_point(self, frm: int, to: int, t: float) -> Tuple[float, float]:
        x1, y1 = self._center(frm)
        x2, y2 = self._center(to)
        x = x1 + (x2 - x1) * t
        y = y1 + (y2 - y1) * t + math.sin(math.pi * t) * self._cell * 0.08
        return x, y

    # ------------------------------------------------------------------ 绘制
    def redraw(self, *_):
        self.canvas.clear()
        if not self.game:
            return
        cell, ox, oy = self._layout()
        with self.canvas:
            PushMatrix()
            Translate(self.x, self.y)
            self._draw_board(cell, ox, oy)
            if self.show_last_move and self.last_move:
                self._draw_last_move()
            if self.show_hints and self.targets:
                self._draw_targets()
            if self.hint and len(self.hint) == 2:
                self._draw_hint()
            self._draw_pieces()
            if self.animating and self.anim_data:
                self._draw_animation()
            PopMatrix()

    def _draw_board(self, cell: float, ox: float, oy: float):
        pad = cell * 0.48
        x, y = ox - pad, oy - pad
        w = cell * 8 + pad * 2
        h = cell * 9 + pad * 2
        Color(0, 0, 0, 0.055)
        RoundedRectangle(pos=(x + 1, y - dp(4)), size=(w, h), radius=[dp(14)])
        Color(*theme.BOARD_TOP)
        RoundedRectangle(pos=(x, y), size=(w, h), radius=[dp(14)])
        Color(*theme.BOARD_EDGE)
        Line(rounded_rectangle=(x + 0.5, y + 0.5, w - 1, h - 1, dp(14)), width=1)
        # 棋盘木色内框
        Color(*theme.BOARD_BOTTOM)
        RoundedRectangle(pos=(x + dp(5), y + dp(5)), size=(w - dp(10), h - dp(10)),
                         radius=[dp(10)])
        Color(*theme.BOARD_TOP)
        RoundedRectangle(pos=(x + dp(8), y + dp(8)), size=(w - dp(16), h - dp(16)),
                         radius=[dp(8)])

        Color(*theme.GRID)
        # 横线
        for row in range(10):
            yy = oy + (9 - row) * cell
            Line(points=[ox, yy, ox + cell * 8, yy], width=1.15)
        # 竖线，中间楚河汉界处断开
        for col in range(9):
            xx = ox + col * cell
            if col in (0, 8):
                Line(points=[xx, oy, xx, oy + cell * 9], width=1.4)
            else:
                Line(points=[xx, oy, xx, oy + cell * 4], width=1.05)
                Line(points=[xx, oy + cell * 5, xx, oy + cell * 9], width=1.05)
        # 九宫斜线
        for top in (0, 7):
            y1 = oy + (9 - top) * cell
            y2 = oy + (9 - (top + 2)) * cell
            Line(points=[ox + 3 * cell, y1, ox + 5 * cell, y2], width=1.15)
            Line(points=[ox + 5 * cell, y1, ox + 3 * cell, y2], width=1.15)
        # 炮兵位标记
        Color(*theme.GRID)
        for row, cols in ((2, (1, 7)), (7, (1, 7)), (3, range(9)), (6, range(9))):
            if row not in (3, 6):
                cols = [c for c in cols if c in (1, 7)]
            for col in (cols if isinstance(cols, range) else cols):
                if row in (3, 6) and col not in (0, 2, 4, 6, 8):
                    continue
                self._draw_mark(ox + col * cell, oy + (9 - row) * cell, cell * 0.12)
        self._text("楚河", ox + cell * 2.0, oy + cell * 4.5, cell * 0.45,
                   theme.rgba(theme.GRID, 0.72))
        self._text("汉界", ox + cell * 6.0, oy + cell * 4.5, cell * 0.45,
                   theme.rgba(theme.GRID, 0.72))

    def _draw_mark(self, x: float, y: float, size: float):
        for sx in (-1, 1):
            for sy in (-1, 1):
                if abs(sx) == 1 and abs(sy) == 1:
                    Line(points=[x + sx * size, y + sy * size * 1.5,
                                 x + sx * size, y + sy * size,
                                 x + sx * size * 1.5, y + sy * size], width=1)

    def _draw_last_move(self):
        move = self.last_move
        if not move:
            return
        for idx in move:
            cx, cy = self._center(idx)
            Color(*theme.rgba(theme.ACCENT, 0.10))
            RoundedRectangle(pos=(cx - self._cell * 0.46, cy - self._cell * 0.46),
                             size=(self._cell * 0.92, self._cell * 0.92),
                             radius=[dp(8)])
            Color(*theme.rgba(theme.ACCENT, 0.55))
            Line(rounded_rectangle=(cx - self._cell * 0.46, cy - self._cell * 0.46,
                                    self._cell * 0.92, self._cell * 0.92, dp(8)), width=1.4)

    def _draw_hint(self):
        frm, to = self.hint
        x1, y1 = self._center(frm)
        x2, y2 = self._center(to)
        Color(*theme.rgba(theme.ACCENT, 0.58))
        Line(points=[x1, y1, x2, y2], width=2.2)
        ang = math.atan2(y2 - y1, x2 - x1)
        size = self._cell * 0.16
        for delta in (-0.46, 0.46):
            px = x2 - math.cos(ang + delta) * size * 1.8
            py = y2 - math.sin(ang + delta) * size * 1.8
            Triangle(points=[x2, y2, px, py, x2 - math.cos(ang) * size * 2.2,
                             y2 - math.sin(ang) * size * 2.2])

    def _draw_targets(self):
        for idx in self.targets:
            cx, cy = self._center(idx)
            piece = self.game.squares[idx]
            if piece:
                Color(*theme.rgba(theme.RED, 0.55))
                Line(circle=(cx, cy, self._cell * 0.46), width=2.0)
            else:
                Color(*theme.rgba(theme.ACCENT, 0.55))
                Ellipse(pos=(cx - self._cell * 0.09, cy - self._cell * 0.09),
                        size=(self._cell * 0.18, self._cell * 0.18))

    def _draw_pieces(self):
        anim_to = self.anim_data.get("to", -1) if self.animating else -1
        for index in range(90):
            if index == anim_to:
                continue
            piece = self.game.squares[index]
            if not piece:
                continue
            cx, cy = self._center(index)
            self._draw_piece(cx, cy, piece, index == self.selected)

    def _draw_piece(self, cx: float, cy: float, piece: int,
                     selected: bool = False, scale: float = 1.0,
                     opacity: float = 1.0, shadow: bool = True):
        side = piece_side(piece)
        r = self._cell * 0.40 * scale
        color = theme.RED if side == RED else theme.TEXT
        if shadow:
            Color(0, 0, 0, 0.13 * opacity)
            Ellipse(pos=(cx - r * 0.92, cy - r * 1.05),
                    size=(r * 1.9, r * 1.9))
        Color(*theme.rgba((0, 0, 0), 0.16 * opacity))
        Ellipse(pos=(cx - r - 1, cy - r - 2), size=(r * 2 + 2, r * 2 + 2))
        Color(*theme.rgba(theme.CARD, opacity))
        Ellipse(pos=(cx - r, cy - r), size=(r * 2, r * 2))
        Color(*theme.rgba(theme.BOARD_BOTTOM, opacity))
        Ellipse(pos=(cx - r * 0.88, cy - r * 0.88), size=(r * 1.76, r * 1.76))
        Color(*theme.rgba(color, 0.72 * opacity))
        Line(circle=(cx, cy, r * 0.86), width=max(1.0, r * 0.075))
        Color(*theme.rgba(color, 0.92 * opacity))
        Line(circle=(cx, cy, r), width=max(1.2, r * 0.09))
        self._text(PIECE_CHARS[side][abs(piece)], cx, cy,
                   max(12, r * 1.12), theme.rgba(color, opacity), bold=True)
        if selected:
            Color(*theme.rgba(theme.ACCENT, 0.92))
            Line(circle=(cx, cy, r + dp(4)), width=2.2)
            Color(*theme.rgba(theme.ACCENT, 0.20))
            Line(circle=(cx, cy, r + dp(7)), width=1.2)

    def _draw_animation(self):
        data = self.anim_data
        frm, to = data["frm"], data["to"]
        t = theme.clamp(self.anim_progress, 0, 1)
        x1, y1 = self._center(frm)
        x2, y2 = self._center(to)
        cx, cy = self._anim_point(frm, to, t)
        # 轨迹
        Color(*theme.rgba(theme.ACCENT, 0.35 * (1 - t * 0.45)))
        Line(points=[x1, y1, cx, cy], width=1.6)
        for i in range(1, 5):
            tt = t * i / 5.0
            px, py = self._anim_point(frm, to, tt)
            a = (1 - abs(i / 5.0 - t)) * 0.25
            if a <= 0:
                continue
            Color(*theme.rgba(theme.ACCENT, a))
            Ellipse(pos=(px - 2, py - 2), size=(4, 4))
        # 被吃棋子淡出
        captured = data.get("captured", 0)
        if captured:
            Color(*theme.rgba(theme.TEXT, 0.10))
            Ellipse(pos=(x2 - self._cell * 0.34, y2 - self._cell * 0.34),
                    size=(self._cell * 0.68, self._cell * 0.68))
            self._draw_piece(x2, y2, captured, scale=1.0 - 0.25 * t,
                             opacity=0.55 * (1 - t), shadow=False)
        # 移动棋子 + 轻微抬升
        Color(*theme.rgba(theme.ACCENT, 0.12))
        Ellipse(pos=(cx - self._cell * 0.33, cy - self._cell * 0.33),
                size=(self._cell * 0.66, self._cell * 0.66))
        self._draw_piece(cx, cy, data["piece"], scale=1.12 - 0.12 * t,
                         opacity=1.0, shadow=True)

    # ------------------------------------------------------------------ 文本
    def _text(self, text: str, cx: float, cy: float, size: float,
              color: Sequence[float], bold: bool = False):
        try:
            label = CoreLabel(text=text, font_name=theme.FONT_NAME,
                              font_size=size, color=color, bold=bold)
            label.refresh()
            texture = label.texture
            Color(1, 1, 1, 1)
            Rectangle(texture=texture,
                      pos=(cx - texture.size[0] / 2, cy - texture.size[1] / 2),
                      size=texture.size)
        except Exception:
            pass
