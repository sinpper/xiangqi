"""本地棋谱列表与逐手回放。"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from xiangqi.board import Board
from xiangqi.constants import BLACK, RED, move_from_uci
from xiangqi.game import Game, GameResult

from . import theme
from .board import BoardView
from .common import (
    BaseScreen, Card, ConfirmSheet, FlatButton, Pill, ScreenHeader, text_label,
)


def _side_of(record) -> int:
    side = record.get("player_side", RED)
    return RED if side in (RED, "red") else BLACK


def _fmt_date(value: str) -> str:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).strftime("%m-%d %H:%M")
    except Exception:
        return str(value)[:16]


def _result_text(record) -> str:
    result = record.get("result") or {}
    text = result.get("text") or "未完成"
    if result.get("reason") == "disconnect":
        return "中断"
    return text


def _result_color(record):
    result = record.get("result") or {}
    winner = result.get("winner")
    side = _side_of(record)
    if winner is None:
        return theme.SUB
    return theme.GREEN if winner == side else theme.DANGER


class RecordRow(Card):
    def __init__(self, record, callback, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(72))
        kwargs.setdefault("padding", [dp(12), dp(8), dp(10), dp(8)])
        kwargs.setdefault("spacing", dp(8))
        super().__init__(**kwargs)
        self.record = record
        self.callback = callback
        side = _side_of(record)
        left = BoxLayout(orientation="vertical", spacing=0)
        mode = "真人" if record.get("mode") == "human" else f"Lv.{record.get('ai_level', 3)}"
        opponent = record.get("ai_name") or ("对手" if record.get("mode") == "human" else "电脑")
        left.add_widget(text_label(f"{opponent} · {mode}", size=13, bold=True, height=dp(22)))
        rating = ""
        if record.get("rating_delta") is not None:
            rating = f"  评分 {record.get('rating_delta'):+d}"
        left.add_widget(text_label(
            f"{_fmt_date(record.get('ended_at', ''))} · {record.get('move_count', len(record.get('moves', [])))} 手{rating}",
            size=10, color=theme.SUB, height=dp(18),
        ))
        self.add_widget(left)
        result = _result_text(record)
        right = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(124), spacing=0)
        right.add_widget(text_label(result, size=11, bold=True, color=_result_color(record),
                                    height=dp(24), halign="right"))
        right.add_widget(text_label("执" + ("红" if side == RED else "黑"), size=10,
                                    color=theme.MUTED, height=dp(18), halign="right"))
        self.add_widget(right)
        arrow = Label(text="›", font_name=theme.FONT_NAME, font_size=sp(24),
                      color=theme.MUTED, size_hint=(None, 1), width=dp(18))
        self.add_widget(arrow)

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self.callback(self.record)
            return True
        return super().on_touch_down(touch)


class RecordsScreen(BaseScreen):
    def __init__(self, app, **kwargs):
        super().__init__(name="records", **kwargs)
        self.app = app
        root = BoxLayout(orientation="vertical", padding=[dp(12), dp(4), dp(12), dp(10)],
                         spacing=dp(8))
        self.add_widget(root)
        self.header = ScreenHeader(title="棋谱记录", subtitle="本地保存的对局",
                                   on_back=lambda: app.go_home())
        root.add_widget(self.header)
        self.summary = text_label("", size=11, color=theme.SUB, height=dp(26))
        root.add_widget(self.summary)
        self.scroll = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.list_box = BoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        self.scroll.add_widget(self.list_box)
        root.add_widget(self.scroll)
        self.empty = text_label("还没有棋谱。完成一局后会自动保存在这里。",
                                size=12, color=theme.SUB, halign="center")
        self.empty.opacity = 0
        root.add_widget(self.empty)

    def on_pre_enter(self, *args):
        self.refresh()

    def refresh(self):
        self.list_box.clear_widgets()
        records = self.app.store.list_records(limit=200)
        self.summary.text = f"{len(records)} 局 · 本地 records 目录"
        if not records:
            self.empty.opacity = 1
            return
        self.empty.opacity = 0
        for rec in records:
            self.list_box.add_widget(RecordRow(rec, self._open))

    def _open(self, record):
        try:
            full = self.app.store.load_record(record.get("id", "")) or record
        except Exception:
            full = record
        screen = ReplayScreen(self.app, full)
        self.app.add_screen(screen)


class ReplayScreen(BaseScreen):
    def __init__(self, app, record, **kwargs):
        super().__init__(name=f"replay-{record.get('id', 'x')}", **kwargs)
        self.app = app
        self.record = record
        self.moves = list(record.get("moves") or [])
        self.total = len(self.moves)
        self.index = 0
        self.player_side = _side_of(record)
        self.move_labels = self._make_move_labels()
        self._build()
        self._show(0)

    def _make_move_labels(self):
        """用初始局面逐步重放，生成中文记谱（记录本身只存 UCI）。"""
        labels = []
        game = Game(
            player_side=self.player_side,
            ai_level=record_level(self.record),
            auto_mode=bool(self.record.get("auto_mode")),
            player_name=self.record.get("player_name") or "棋手",
            ai_name=self.record.get("ai_name") or "电脑",
            initial_fen=self.record.get("initial_fen"),
            mode=self.record.get("mode", "ai"),
        )
        for mv in self.moves:
            uci = mv.get("uci", "")
            try:
                frm, to = move_from_uci(uci)
                side = RED if mv.get("side") == "red" else BLACK
                rec = game.apply_move((frm, to), by_player=(side == self.player_side))
                labels.append(rec.zh if rec else uci)
            except Exception:
                labels.append(uci)
        return labels

    def _build(self):
        root = BoxLayout(orientation="vertical", padding=[dp(8), dp(2), dp(8), dp(8)],
                         spacing=dp(6))
        self.add_widget(root)
        self.header = ScreenHeader(title="逐手回放", subtitle="从初始局面开始",
                                   on_back=self._back, action_text="关闭",
                                   on_action=self._back)
        root.add_widget(self.header)
        status = Card(size_hint_y=None, height=dp(62),
                      padding=[dp(12), dp(8), dp(12), dp(8)], spacing=dp(2))
        self.title = text_label("复盘模式", size=16, bold=True, height=dp(24))
        status.add_widget(self.title)
        self.sub = text_label("", size=11, color=theme.SUB, height=dp(22))
        status.add_widget(self.sub)
        root.add_widget(status)

        self.board = BoardView(size_hint=(1, 1), interactive=False)
        root.add_widget(self.board)

        nav = Card(size_hint_y=None, height=dp(58),
                   padding=[dp(12), dp(8), dp(12), dp(8)], spacing=dp(10))
        nav_row = BoxLayout(orientation="horizontal", spacing=dp(8))
        self.prev_btn = FlatButton(text="←", variant="arrow", size_hint_x=None,
                                   width=dp(62), font_size=sp(22))
        self.prev_btn.bind(on_release=lambda *_: self._show(self.index - 1))
        nav_row.add_widget(self.prev_btn)
        self.counter = text_label("第 0 / 0 手", size=14, bold=True, halign="center")
        nav_row.add_widget(self.counter)
        self.next_btn = FlatButton(text="→", variant="arrow", size_hint_x=None,
                                   width=dp(62), font_size=sp(22))
        self.next_btn.bind(on_release=lambda *_: self._show(self.index + 1))
        nav_row.add_widget(self.next_btn)
        nav.add_widget(nav_row)
        nav.add_widget(text_label("使用 ← / → 逐手回放，棋盘为只读", size=10,
                                  color=theme.MUTED, height=dp(18), halign="center"))
        root.add_widget(nav)

        scroll = ScrollView(size_hint_y=None, height=dp(120), do_scroll_x=False,
                            bar_width=dp(2))
        self.move_box = BoxLayout(orientation="vertical", spacing=dp(2), size_hint_y=None)
        self.move_box.bind(minimum_height=self.move_box.setter("height"))
        scroll.add_widget(self.move_box)
        root.add_widget(scroll)
        self._build_move_list()

    def _build_move_list(self):
        self.move_box.clear_widgets()
        for i, mv in enumerate(self.moves):
            side = mv.get("side", "red")
            color = theme.RED if side == "red" else theme.TEXT
            label = text_label(f"{i + 1:>3}.  {self.move_labels[i]}",
                               size=11, color=color, height=dp(18))
            self.move_box.add_widget(label)

    def _game_at(self, index: int) -> Game:
        game = Game(
            player_side=self.player_side,
            ai_level=record_level(self.record),
            auto_mode=bool(self.record.get("auto_mode")),
            player_name=self.record.get("player_name") or "棋手",
            ai_name=self.record.get("ai_name") or "电脑",
            initial_fen=self.record.get("initial_fen"),
            mode=self.record.get("mode", "ai"),
        )
        for mv in self.moves[:index]:
            try:
                frm, to = move_from_uci(mv.get("uci", ""))
                game.apply_move((frm, to), by_player=(mv.get("side") == ("red" if self.player_side == RED else "black")))
            except Exception:
                pass
        if index >= self.total:
            res = self.record.get("result") or {}
            game.result = GameResult(res.get("winner"), res.get("reason", "finished"),
                                     res.get("text", "对局结束"))
        return game

    def _show(self, index: int):
        index = max(0, min(self.total, index))
        self.index = index
        game = self._game_at(index)
        self.board.set_game(game.board, self.player_side, game.last_move)
        self.board.interactive = False
        self.board.clear_selection()
        self.counter.text = f"第 {index} / {self.total} 手"
        self.prev_btn.disabled = False
        self.next_btn.disabled = False
        self.prev_btn.opacity = 0.35 if index <= 0 else 1
        self.next_btn.opacity = 0.35 if index >= self.total else 1
        if index == 0:
            self.title.text = "初始局面"
            self.sub.text = "点击 → 逐手回放"
        elif index >= self.total:
            self.title.text = (self.record.get("result") or {}).get("text", "终局")
            self.sub.text = "已到终局 · 可点击 ← 回看"
        else:
            mv = self.moves[index - 1]
            text = self.move_labels[index - 1] if index - 1 < len(self.move_labels) else mv.get("uci", "")
            self.title.text = f"第 {index} / {self.total} 手"
            self.sub.text = f"上一步：{text} · 使用 ← / → 逐手回放"

    def _back(self):
        self.app.go_records()


def record_level(record) -> int:
    level = record.get("ai_level")
    try:
        level = int(level)
    except Exception:
        level = 3
    return max(1, min(6, level))
