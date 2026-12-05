"""Kivy 应用入口：屏幕管理、配置/档案装配、页面跳转。"""
from __future__ import annotations

import os
import random
from typing import Optional

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.label import Label

from xiangqi.config import Config
from xiangqi.constants import BLACK, RED
from xiangqi.game import Game
from xiangqi.history import HistoryStore, Profile

from . import theme
from .common import MessageSheet
from .home import HomeScreen
from .records import RecordsScreen, ReplayScreen
from .settings import SettingsScreen
from .newgame import NewGameSheet
from .game import GameScreen


class XiangqiApp(App):
    title = "中国象棋"

    def build(self):
        theme.register_font()
        theme.apply_theme()
        self.icon = os.path.join(theme.ASSETS_DIR, "icons", "app.png")
        if not os.environ.get("XIANGQI_HOME"):
            os.environ["XIANGQI_HOME"] = self.user_data_dir
        Window.softinput_mode = "below_target"
        self.config = Config()
        self.store = HistoryStore(self.config.root)
        self.profile = Profile(self.store.profile_path)
        from kivy.uix.screenmanager import NoTransition, ScreenManager
        self.sm = ScreenManager(transition=NoTransition())
        self.home = HomeScreen(self)
        self.sm.add_widget(self.home)
        self.sm.current = "home"
        Window.bind(on_keyboard=self._on_keyboard)
        return self.sm

    # ------------------------------------------------------------------ 页面
    def add_screen(self, screen):
        if screen.name in [s.name for s in self.sm.screens]:
            self.sm.remove_widget(self.sm.get_screen(screen.name))
        self.sm.add_widget(screen)
        self.sm.current = screen.name
        return screen

    def go_home(self):
        current = self.sm.current_screen
        if current is not self.home and hasattr(current, "shutdown"):
            try:
                current.shutdown()
            except Exception:
                pass
        self.sm.current = "home"

    def open_new_game(self):
        NewGameSheet(self, self.start_ai_game).open()

    def start_ai_game(self, side: int, level: int, auto: bool):
        name = str(self.config.get("player_name", "棋手"))
        game = Game(
            player_side=side, ai_level=max(1, int(level)), auto_mode=bool(auto),
            player_name=name, ai_name="电脑",
        )
        self.add_screen(GameScreen(self, game))
        self.config.set("difficulty", int(level))
        self.config.set("auto_strength", bool(auto))
        self.config.save()

    def start_human_game(self, payload: dict, session):
        side = payload.get("side", RED)
        side = RED if side in (RED, "red") else BLACK
        opponent = payload.get("opponent") or "对手"
        game = Game(
            player_side=side, ai_level=3, auto_mode=False,
            player_name=str(self.config.get("player_name", "棋手")),
            ai_name=str(opponent), initial_fen=payload.get("initial_fen"), mode="human",
        )
        self.add_screen(GameScreen(self, game, online=session))

    def open_records(self, select_latest: bool = False):
        try:
            records = self.store.list_records(limit=200)
        except Exception:
            records = []
        if select_latest and records:
            self.add_screen(ReplayScreen(self, records[0]))
            return
        self.add_screen(RecordsScreen(self))

    def open_settings(self):
        self.add_screen(SettingsScreen(self))

    def open_online_setup(self):
        from .online import OnlineSetupSheet
        OnlineSetupSheet(self).open()

    # ------------------------------------------------------------------ 提示
    def show_message(self, title: str, message: str, on_close=None):
        sheet = MessageSheet(title, message, height=dp(250))
        if on_close:
            # MessageSheet 的确认按钮在关闭后调用
            sheet.footer.clear_widgets()
            sheet.add_footer_button("知道了", lambda: (sheet.close(), on_close()), "primary")
        sheet.open()

    def toast(self, text: str):
        try:
            sheet = MessageSheet("提示", str(text), height=dp(190))
            sheet.open()
            Clock.schedule_once(lambda *_: sheet.close(), 1.6)
        except Exception:
            pass

    def _on_keyboard(self, _window, key, *_args):
        if key != 27:
            return False
        current = self.sm.current_screen
        if current is self.home:
            return False
        if hasattr(current, "_on_back"):
            current._on_back()
        else:
            self.go_home()
        return True

    def on_stop(self):
        try:
            current = self.sm.current_screen
            if hasattr(current, "shutdown"):
                current.shutdown()
        except Exception:
            pass
