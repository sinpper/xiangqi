"""移动端对局界面：人机与局域网真人共用。"""
from __future__ import annotations

import threading
import time
import uuid
from typing import Optional

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.spinner import Spinner

from xiangqi.ai import DIFFICULTIES, difficulty
from xiangqi.constants import BLACK, RED, sq, uci_from_move
from xiangqi.game import Game, GameResult
from xiangqi.search import SearchLimits, XiangqiEngine

from . import theme
from .board import BoardView
from .common import (
    BaseScreen, Card, ConfirmSheet, FlatButton, IconButton, Pill, Sheet,
    ScreenHeader, text_label,
)


class Avatar(Label):
    def __init__(self, side=RED, **kwargs):
        kwargs.setdefault("font_name", theme.FONT_NAME)
        kwargs.setdefault("font_size", sp(19))
        kwargs.setdefault("bold", True)
        kwargs.setdefault("color", theme.RED if side == RED else theme.TEXT)
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("size", (dp(40), dp(40)))
        super().__init__(text="帅" if side == RED else "将", **kwargs)
        self.side = side
        with self.canvas.before:
            self._fill = Color(*theme.RED_SOFT if side == RED else theme.CARD_ALT)
            self._circle = Ellipse()
        self.bind(pos=self._sync, size=self._sync)
        self._sync()

    def _sync(self, *_):
        self._circle.pos = self.pos
        self._circle.size = self.size


class PlayerBar(Card):
    def __init__(self, side=RED, name="棋手", subtitle="", **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(58))
        kwargs.setdefault("padding", [dp(10), dp(7), dp(10), dp(7)])
        kwargs.setdefault("spacing", dp(8))
        super().__init__(**kwargs)
        self.side = side
        self.add_widget(Avatar(side))
        box = BoxLayout(orientation="vertical", spacing=0)
        self.name_label = text_label(name, size=14, bold=True, height=dp(24))
        self.sub_label = text_label(subtitle, size=10, color=theme.SUB, height=dp(18))
        box.add_widget(self.name_label)
        box.add_widget(self.sub_label)
        self.add_widget(box)
        self.badge = Pill("", bg=theme.GREEN_SOFT, fg=theme.GREEN)
        self.badge.opacity = 0
        self.add_widget(self.badge)

    def set_active(self, active: bool, badge: str = ""):
        if active:
            self.bg_color = theme.BLUE_SOFT
            self.border_color = theme.ACCENT
        else:
            self.bg_color = theme.CARD
            self.border_color = theme.BORDER
        self.badge.text = badge
        self.badge.opacity = 1 if badge else 0

    def set_name(self, name: str, subtitle: str):
        self.name_label.text = name
        self.sub_label.text = subtitle


class GameScreen(BaseScreen):
    def __init__(self, app, game: Game, online=None, **kwargs):
        super().__init__(name=f"game-{uuid.uuid4().hex[:6]}", **kwargs)
        self.app = app
        self.game = game
        self.online = online
        self.engine = XiangqiEngine()
        self._token = 0
        self._busy = False
        self._pending_uci = None
        self._pending_event = None
        self._pending_token = 0
        self._finished = False
        self._hint_running = False
        self._clock_event = None
        self._last_result_record = None
        self._syncing_level = False
        self._build()
        self.board.set_game(self.game.board, self.game.player_side,
                            self.game.last_move)
        self.board.move_callback = self._on_board_move
        self._refresh()
        self._clock_event = Clock.schedule_interval(self._tick, 0.5)
        if self.online is not None:
            self._bind_online()
        elif self.game.ai_turn:
            Clock.schedule_once(lambda *_: self._start_ai(), 0.6)

    # ------------------------------------------------------------------ UI
    def _build(self):
        root = BoxLayout(orientation="vertical", padding=[dp(8), dp(2), dp(8), dp(8)],
                         spacing=dp(6))
        self.add_widget(root)
        self.header = ScreenHeader(
            title="对局", subtitle="人机对战" if self.game.mode == "ai" else "真人对战 · 局域网",
            on_back=self._on_back, action_text="棋谱", on_action=lambda: self.app.open_records(),
        )
        root.add_widget(self.header)

        status = Card(size_hint_y=None, height=dp(68),
                      padding=[dp(12), dp(8), dp(12), dp(8)], spacing=dp(2))
        top = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(26))
        self.turn_label = text_label("轮到你走棋", size=16, bold=True, height=dp(26))
        top.add_widget(self.turn_label)
        self.mode_pill = Pill("人机对战", bg=theme.ACCENT_SOFT, fg=theme.ACCENT)
        top.add_widget(self.mode_pill)
        status.add_widget(top)
        line = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(24))
        self.sub_label = text_label("第 1 回合 · 红方行棋", size=11, color=theme.SUB,
                                    height=dp(24))
        line.add_widget(self.sub_label)
        self.timer_label = text_label("00:00", size=11, color=theme.MUTED,
                                      height=dp(24), halign="right")
        self.timer_label.size_hint_x = None
        self.timer_label.width = dp(52)
        line.add_widget(self.timer_label)
        status.add_widget(line)
        root.add_widget(status)

        self.board = BoardView(size_hint=(1, 1))
        root.add_widget(self.board)

        self.opponent_bar = PlayerBar(
            side=BLACK if self.game.player_side == RED else RED,
            name=self.game.ai_name if self.game.mode == "ai" else "对手",
            subtitle="",
        )
        root.add_widget(self.opponent_bar)
        self.self_bar = PlayerBar(side=self.game.player_side, name=self.app.config.get("player_name"),
                                  subtitle="")
        root.add_widget(self.self_bar)

        self.controls = Card(size_hint_y=None, height=dp(154),
                             padding=[dp(12), dp(8), dp(12), dp(8)], spacing=dp(6))
        level_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(40),
                              spacing=dp(8))
        level_row.add_widget(text_label("电脑强度", size=12, color=theme.SUB,
                                       bold=True, height=dp(40)))
        self.level_spinner = Spinner(
            text="自动 · 按近期表现匹配",
            values=["自动 · 按近期表现匹配"] + [f"{i}  {d.name}" for i, d in DIFFICULTIES.items()],
            size_hint=(None, 1), width=dp(200),
            font_name=theme.FONT_NAME, font_size=sp(12),
            background_normal="", background_color=theme.CARD_ALT,
            color=theme.TEXT,
        )
        self.level_spinner.bind(text=self._on_level_selected)
        level_row.add_widget(self.level_spinner)
        self.controls.add_widget(level_row)
        self.level_detail = text_label("", size=10, color=theme.MUTED, height=dp(18))
        self.controls.add_widget(self.level_detail)

        main_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44),
                             spacing=dp(8))
        self.new_btn = FlatButton(text="新对局", variant="primary")
        self.new_btn.bind(on_release=lambda *_: self._on_new_game())
        main_row.add_widget(self.new_btn)
        self.undo_btn = FlatButton(text="悔棋", variant="secondary", size_hint_x=None,
                                   width=dp(82))
        self.undo_btn.bind(on_release=lambda *_: self._on_undo())
        main_row.add_widget(self.undo_btn)
        self.hint_btn = FlatButton(text="提示", variant="secondary", size_hint_x=None,
                                   width=dp(82))
        self.hint_btn.bind(on_release=lambda *_: self._on_hint())
        main_row.add_widget(self.hint_btn)
        main_row.add_widget(FlatButton(text="认输", variant="danger", size_hint_x=None,
                                       width=dp(82), on_release=lambda *_: self._on_resign()))
        self.controls.add_widget(main_row)
        root.add_widget(self.controls)
        self.level_row = level_row
        self.main_row = main_row

    # ------------------------------------------------------------------ 状态
    def _refresh(self):
        game = self.game
        if game.is_over and game.result:
            self.turn_label.text = game.result.text
            self.turn_label.color = theme.RED if game.result.winner is not None else theme.TEXT
        elif self._busy:
            self.turn_label.text = "等待房主确认…" if game.mode == "human" else "电脑思考中…"
            self.turn_label.color = theme.SUB
        elif game.player_turn:
            self.turn_label.text = "轮到你走棋"
            self.turn_label.color = theme.ACCENT
        else:
            self.turn_label.text = "等待对方走棋" if game.mode == "human" else "电脑行棋"
            self.turn_label.color = theme.SUB
        if game.result and game.result.text:
            self.mode_pill.text = "对局结束"
            self.mode_pill.bg = theme.GREEN_SOFT
            self.mode_pill.color = theme.GREEN
        elif game.mode == "human":
            self.mode_pill.text = "真人对战"
            self.mode_pill.bg = theme.RED_SOFT
            self.mode_pill.color = theme.RED
        else:
            self.mode_pill.text = "人机对战"
            self.mode_pill.bg = theme.ACCENT_SOFT
            self.mode_pill.color = theme.ACCENT
        side_name = "红方" if game.board.side == RED else "黑方"
        turn_no = len(game.moves) // 2 + 1
        if game.is_over and game.result:
            sub = game.result.text
        elif game.moves:
            last = game.moves[-1]
            sub = f"第 {turn_no} 回合 · {side_name}行棋 · 上一步：{last.zh}"
        else:
            sub = f"第 1 回合 · {side_name}行棋 · 点击棋子开始"
        self.sub_label.text = sub
        self.timer_label.text = self._format_time(game.elapsed_seconds())

        if game.mode == "ai":
            d = difficulty(max(1, game.ai_level))
            self.opponent_bar.set_name(
                f"电脑 · Lv.{d.level} {d.name}",
                f"评分 {d.rating}" + (" · 自动" if game.auto_mode else " · 固定"),
            )
            self.self_bar.set_name(
                self.app.config.get("player_name"),
                f"你 · 执{'红' if game.player_side == RED else '黑'} · 评分 {self.app.profile.rating}",
            )
            auto_text = (
                f"自动强度 · 当前 Lv.{game.ai_level} · 表现评分 "
                f"{self.app.profile.rating}，按模型评估调整"
                if game.auto_mode else "固定强度，可在下方下拉栏调整"
            )
            self.level_detail.text = auto_text
            self._sync_level_widget()
        else:
            opp_side = BLACK if game.player_side == RED else RED
            self.opponent_bar.set_name(
                game.ai_name or "对手",
                f"对手 · 真人 · 执{'红' if opp_side == RED else '黑'}",
            )
            self.self_bar.set_name(
                self.app.config.get("player_name"),
                f"你 · 真人 · 执{'红' if game.player_side == RED else '黑'}",
            )
            self.level_detail.text = "联机对局 · 执子由房主分配"

        if game.is_over:
            self.opponent_bar.set_active(False, "")
            self.self_bar.set_active(False, "")
        elif game.player_turn and not self._busy:
            self.self_bar.set_active(True, "行棋中")
            self.opponent_bar.set_active(False, "")
        else:
            self.self_bar.set_active(False, "")
            self.opponent_bar.set_active(True, "思考中" if game.mode == "ai" else "行棋中")
        self._refresh_buttons()
        self.board.last_move = game.last_move
        self.board.redraw()

    def _sync_level_widget(self):
        if self.game.mode != "ai":
            return
        self._syncing_level = True
        try:
            if self.game.auto_mode:
                self.level_spinner.text = "自动 · 按近期表现匹配"
            else:
                d = difficulty(max(1, self.game.ai_level))
                self.level_spinner.text = f"{d.level}  {d.name}"
        finally:
            self._syncing_level = False

    def _on_level_selected(self, spinner, text):
        if self._syncing_level or self.game.mode != "ai" or self.game.is_over:
            return
        raw = (text or "").strip()
        if raw.startswith("自动"):
            auto, level = True, int(self.app.profile.auto_level())
        else:
            try:
                level = int(raw.split()[0])
            except (ValueError, IndexError):
                return
            auto = False
        self.game.auto_mode = auto
        self.game.ai_level = max(1, min(6, level))
        self.app.config.set("auto_strength", auto)
        self.app.config.set("difficulty", self.game.ai_level)
        self.app.config.save()
        self._refresh()
        if self.game.ai_turn and not self._busy:
            Clock.schedule_once(lambda *_: self._start_ai(), 0.12)

    def _refresh_buttons(self):
        active = not self.game.is_over
        if self.game.mode == "human":
            self.undo_btn.disabled = True
            self.hint_btn.disabled = True
            self.level_spinner.disabled = True
            self.level_row.opacity = 0.35
            self.new_btn.text = "退出房间"
            self.undo_btn.opacity = 0.35
            self.hint_btn.opacity = 0.35
        else:
            self.undo_btn.disabled = not active or self._busy
            self.hint_btn.disabled = not active or self._busy
            self.level_spinner.disabled = False
            self.level_row.opacity = 1
            self.new_btn.text = "新对局"
            self.undo_btn.opacity = 1
            self.hint_btn.opacity = 1
        self.board.interactive = (
            active and not self._busy and self.game.player_turn
            and not self.board.animating
        )

    def _tick(self, *_):
        if self.game:
            self.timer_label.text = self._format_time(self.game.elapsed_seconds())

    @staticmethod
    def _format_time(seconds: float) -> str:
        seconds = max(0, int(seconds))
        return f"{seconds // 60:02d}:{seconds % 60:02d}"

    # ------------------------------------------------------------------ 玩家走子
    def _on_board_move(self, frm: int, to: int):
        if self.game.is_over or self._busy or not self.game.player_turn:
            return
        uci = uci_from_move(frm, to)
        if self.online is not None and self.online.is_guest:
            self._begin_pending(uci)
            self._busy = True
            self._refresh()
            if not self.online.send_move(uci, self.game.player_side):
                self._clear_pending("发送失败，请检查连接")
            return
        try:
            record = self.game.apply_move((frm, to), by_player=True)
        except Exception:
            return
        if self.online is not None:
            self.online.send_move(record.uci, record.side)
        self._animate_and_after(record)

    def _apply_ai_move(self, result):
        if self._finished or not self.game.ai_turn:
            return
        move = result.move if result is not None else None
        if move is None:
            moves = self.game.board.legal_moves()
            if not moves:
                self._finish()
                return
            move = moves[0]
        try:
            record = self.game.apply_move(move, by_player=False)
        except Exception:
            self._busy = False
            self._refresh()
            return
        self._busy = False
        self._animate_and_after(record)

    def _animate_and_after(self, record):
        self._refresh()
        self.board.interactive = False
        animations = bool(self.app.config.get("animations"))
        self.board.animate_move(record, 0.18, self._after_move, enabled=animations)

    def _after_move(self):
        self._busy = False
        self._refresh()
        if self.game.is_over:
            self._finish()
        elif self.game.mode == "ai" and self.game.ai_turn:
            Clock.schedule_once(lambda *_: self._start_ai(), 0.12)

    # ------------------------------------------------------------------ AI
    def _start_ai(self):
        if self._finished or self.game.is_over or self._busy:
            return
        if self.game.mode != "ai" or not self.game.ai_turn:
            return
        token = self._token = self._token + 1
        self._busy = True
        self._refresh()
        level = max(1, int(self.game.ai_level))
        board = self.game.board.copy()
        limits = difficulty(level).limits()

        def work():
            result = None
            try:
                result = self.engine.search(board, limits)
            except Exception:
                result = None
            Clock.schedule_once(lambda *_: self._ai_done(token, result), 0)

        threading.Thread(target=work, name="mobile-ai", daemon=True).start()

    def _ai_done(self, token: int, result):
        if token != self._token or self._finished:
            return
        self._apply_ai_move(result)

    # ------------------------------------------------------------------ 操作
    def _on_undo(self):
        if self.game.mode == "human" or self._busy or self.game.is_over:
            return
        if not self.game.undo_for_player():
            self.app.toast("当前没有可撤销的走子")
            return
        self._token += 1
        self.engine.cancel()
        self._busy = False
        self.board.stop_animation(notify=False)
        self._refresh()
        self.board.clear_selection()

    def _on_hint(self):
        if self._busy or self.game.is_over or self.game.mode == "human":
            return
        self._busy = True
        self._refresh()
        token = self._token = self._token + 1
        board = self.game.board.copy()

        def work():
            result = None
            try:
                engine = XiangqiEngine()
                result = engine.search(board, SearchLimits(max_depth=3, time_ms=500,
                                                           full_root=True))
            except Exception:
                result = None
            Clock.schedule_once(lambda *_: self._hint_done(token, result), 0)

        threading.Thread(target=work, name="mobile-hint", daemon=True).start()

    def _hint_done(self, token, result):
        if token != self._token or self._finished:
            return
        self._busy = False
        self._refresh()
        if result is not None and result.move:
            self.board.show_hint_move(result.move[0], result.move[1])
            self.app.toast("已标出建议着法")

    def _on_resign(self):
        if self.game.is_over:
            return

        def do_resign():
            self._token += 1
            self.engine.cancel()
            self.game.resign(self.game.player_side)
            if self.online is not None:
                self.online.send_resign(self.game.player_side)
            self._finish()

        ConfirmSheet("认输", "确定要认输吗？本局将立即结束。",
                     confirm_text="认输", dangerous=True, on_confirm=do_resign).open()

    def _on_new_game(self):
        if self.online is not None:
            self._on_back()
            return
        if self.game.move_count or not self.game.is_over:
            def do_new():
                self.shutdown()
                self.app.open_new_game()
            ConfirmSheet("开始新对局", "当前对局尚未结束，确定要离开吗？",
                         confirm_text="新对局", on_confirm=do_new).open()
        else:
            self.shutdown()
            self.app.open_new_game()

    def _on_back(self):
        if self.online is not None and not self.game.is_over:
            ConfirmSheet("退出房间", "离开后当前联机对局将结束。",
                         confirm_text="退出", dangerous=True,
                         on_confirm=self._leave_online).open()
            return
        if not self.game.is_over and self.game.move_count:
            def leave():
                self._archive_abandoned()
                self.shutdown()
                self.app.go_home()
            ConfirmSheet("返回首页", "当前对局尚未结束，确定要离开吗？",
                         confirm_text="离开", on_confirm=leave).open()
        else:
            self.shutdown()
            self.app.go_home()

    def _archive_abandoned(self):
        if self._finished:
            return
        try:
            self.game.abandon()
            rec = self.game.build_record(note="未完成")
            if self.app.config.get("auto_save"):
                self.app.store.save_record(rec)
        except Exception:
            pass

    def _leave_online(self):
        self._token += 1
        if self.online is not None and not self.game.is_over:
            try:
                self.game.result = GameResult(None, "disconnect", "对局中断 · 主动退出")
            except Exception:
                pass
        self.shutdown()
        self.app.go_home()

    # ------------------------------------------------------------------ 联机
    def _begin_pending(self, uci: str):
        self._pending_token += 1
        token = self._pending_token
        self._pending_uci = str(uci)
        if self._pending_event is not None:
            self._pending_event.cancel()
        self._pending_event = Clock.schedule_once(
            lambda *_: self._pending_timeout(token), 6.0
        )

    def _clear_pending(self, message: str = ""):
        self._pending_token += 1
        if self._pending_event is not None:
            self._pending_event.cancel()
            self._pending_event = None
        self._pending_uci = None
        self._busy = False
        self._refresh()
        if message:
            self.app.toast(str(message))

    def _pending_timeout(self, token: int):
        if token != self._pending_token:
            return
        self._pending_event = None
        self._pending_uci = None
        self._busy = False
        self._refresh()
        self.app.toast("房主未确认这步棋，请检查连接")

    def _bind_online(self):
        self.online.move_received = self._network_move
        self.online.move_rejected = self._network_reject
        self.online.resigned = self._network_resign
        self.online.peer_left = self._network_left
        self.online.error = self._network_error
        self.header.set_title("真人对战", "局域网 · 房主权威")
        self.mode_pill.text = "真人对战"

    def _network_move(self, uci: str, side_name: str):
        Clock.schedule_once(lambda *_: self._do_network_move(uci, side_name), 0)

    def _do_network_move(self, uci: str, side_name: str):
        if self._finished or self.game.is_over:
            if self.online.is_host:
                self.online.send_reject(uci, "对局已结束")
            return
        side = RED if side_name == "red" else BLACK
        if self.game.board.side != side:
            if self.online.is_host:
                self.online.send_reject(uci, "还没轮到你走棋")
            if self._pending_uci:
                self._clear_pending("房主未接受这步棋，请等待同步")
            return
        try:
            frm = (ord(uci[0]) - 97) + (9 - int(uci[1])) * 9
            to = (ord(uci[2]) - 97) + (9 - int(uci[3])) * 9
            record = self.game.apply_move((frm, to), by_player=(side == self.game.player_side))
        except Exception:
            if self.online.is_host:
                self.online.send_reject(uci, "这步棋不合法")
            if self._pending_uci:
                self._clear_pending("房主判定这步棋不合法")
            return
        if self.online.is_host:
            self.online.send_move(record.uci, record.side)
        self._clear_pending()
        self._animate_and_after(record)

    def _network_reject(self, uci: str, reason: str):
        Clock.schedule_once(lambda *_: self._do_network_reject(uci, reason), 0)

    def _do_network_reject(self, uci: str, reason: str):
        if self._pending_uci is None:
            return
        if self._pending_uci != uci:
            return
        self._clear_pending(reason or "房主未接受这步棋")

    def _network_resign(self, side_name: str):
        Clock.schedule_once(lambda *_: self._do_network_resign(side_name), 0)

    def _do_network_resign(self, side_name: str):
        if self._finished or self.game.is_over:
            return
        side = RED if side_name == "red" else BLACK
        self.game.resign(side)
        self._finish()

    def _network_left(self, name: str):
        Clock.schedule_once(lambda *_: self._do_network_left(), 0)

    def _do_network_left(self):
        if self._finished or self.game.is_over:
            return
        self.game.result = GameResult(None, "disconnect", "对局中断 · 对方已离开")
        self._finish()

    def _network_error(self, message: str):
        Clock.schedule_once(lambda *_: self.app.toast(str(message)[:80]), 0)

    # ------------------------------------------------------------------ 结算
    def _finish(self):
        if self._finished:
            return
        self._finished = True
        self._busy = False
        self._pending_uci = None
        self._pending_token += 1
        if self._pending_event is not None:
            self._pending_event.cancel()
            self._pending_event = None
        self._token += 1
        self.engine.cancel()
        if self._clock_event:
            self._clock_event.cancel()
            self._clock_event = None
        self.board.stop_animation(notify=False)
        self._refresh()
        record = None
        try:
            if self.game.mode == "ai" and self.game.result:
                before = self.app.profile.rating
                winner = self.game.result.winner
                score = 0.5 if winner is None else (1.0 if winner == self.game.player_side else 0.0)
                d = difficulty(max(1, self.game.ai_level))
                result = self.app.profile.record_result(
                    d.rating, score, d.level, moves_count=self.game.move_count,
                )
                self.app.profile.save()
                record = self.game.build_record(
                    rating_before=before, rating_after=result.get("after"),
                    note="人机对战",
                )
            else:
                record = self.game.build_record(note="真人对战")
            if self.app.config.get("auto_save") and record is not None:
                self.app.store.save_record(record)
        except Exception:
            record = None
        self._last_result_record = record
        self._show_result(record)

    def _show_result(self, record):
        game = self.game
        if game.result is None:
            text = "对局结束"
            detail = ""
        else:
            text = game.result.text
            reason_labels = {
                "resign": "认输", "disconnect": "断线", "checkmate": "将死",
                "stalemate": "困毙", "repetition": "三次重复",
                "sixty_move": "60 回合自然限着", "finished": "对局结束",
            }
            detail = reason_labels.get(game.result.reason, game.result.reason)
        if record and record.get("rating_delta") is not None:
            delta = record["rating_delta"]
            rating_text = f"评分 {record.get('rating_before')} → {record.get('rating_after')}  ({delta:+d})"
        elif game.mode == "human":
            rating_text = "真人对战，不计入人机评分"
        else:
            rating_text = ""
        sheet = ResultSheet(self.app, text, detail, rating_text,
                            record is not None, self)
        self.result_sheet = sheet
        sheet.open()

    def shutdown(self):
        self._token += 1
        self._pending_token += 1
        if self._pending_event is not None:
            self._pending_event.cancel()
            self._pending_event = None
        self._pending_uci = None
        try:
            self.engine.cancel()
        except Exception:
            pass
        if self._clock_event:
            self._clock_event.cancel()
            self._clock_event = None
        if self.online is not None:
            try:
                self.online.close(notify=True)
            except Exception:
                pass
            self.online = None

    def on_leave(self, *args):
        # 由 App 在切换前显式 shutdown；这里兜底停止时钟
        if self._clock_event:
            self._clock_event.cancel()
            self._clock_event = None


class ResultSheet(Sheet):
    def __init__(self, app, title, detail, rating_text, has_record, game_screen, **kwargs):
        super().__init__(title="对局结束", height=dp(300), **kwargs)
        self.app = app
        self.game_screen = game_screen
        is_win = game_screen.game.result is not None and \
            game_screen.game.result.winner == game_screen.game.player_side
        big = Label(text=title, font_name=theme.FONT_NAME, font_size=sp(30),
                    bold=True, color=theme.GREEN if is_win else theme.TEXT,
                    size_hint_y=None, height=dp(48), halign="center")
        self.content.add_widget(big)
        if detail:
            self.content.add_widget(text_label(detail, size=12, color=theme.SUB,
                                               height=dp(24), halign="center"))
        if rating_text:
            self.content.add_widget(text_label(rating_text, size=13, color=theme.ACCENT,
                                               height=dp(28), halign="center"))
        self.content.add_widget(text_label(f"总手数 {game_screen.game.move_count} 手",
                                           size=12, color=theme.SUB, height=dp(22),
                                           halign="center"))
        if game_screen.game.mode == "ai":
            self.add_footer_button("再来一局", self._again, "primary")
        if has_record:
            self.add_footer_button("查看棋谱", self._records, "secondary")
        self.add_footer_button("关闭", self.close, "ghost")

    def _again(self):
        self.close()
        self.game_screen.shutdown()
        self.app.open_new_game()

    def _records(self):
        self.close()
        self.app.open_records(select_latest=True)
