"""移动端偏好设置。"""
from __future__ import annotations

from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView

from . import theme
from .common import (BaseScreen, Card, FlatButton, ScreenHeader, ToggleRow,
                     text_input, text_label)


class SettingsScreen(BaseScreen):
    def __init__(self, app, **kwargs):
        super().__init__(name="settings", **kwargs)
        self.app = app
        root = BoxLayout(orientation="vertical", padding=[dp(12), dp(4), dp(12), dp(10)],
                         spacing=dp(8))
        self.add_widget(root)
        root.add_widget(ScreenHeader(title="设置", subtitle="偏好保存在本机 config 中",
                                     on_back=lambda: app.go_home()))
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(3))
        content = BoxLayout(orientation="vertical", spacing=dp(10), size_hint_y=None)
        content.bind(minimum_height=content.setter("height"))
        scroll.add_widget(content)
        root.add_widget(scroll)

        card = Card(size_hint_y=None, height=dp(420), padding=[dp(14), dp(10)], spacing=dp(2))
        card.add_widget(text_label("玩家", size=13, bold=True, height=dp(24)))
        name_label = text_label("昵称", size=12, color=theme.SUB, height=dp(22))
        card.add_widget(name_label)
        self.name_input = text_input(
            text="", height=dp(44),
        )
        card.add_widget(self.name_input)
        card.add_widget(BoxLayout(size_hint_y=None, height=dp(8)))
        self.sound = ToggleRow("音效", "落子、吃子与将军提示音")
        self.animations = ToggleRow("界面动画", "棋子移动与页面过渡")
        self.hints = ToggleRow("落点提示", "选中棋子时显示合法落点")
        self.last_move = ToggleRow("标记上一步", "高亮双方最近一步")
        self.auto_save = ToggleRow("自动保存棋谱", "对局结束后写入本地 records")
        for row in (self.sound, self.animations, self.hints, self.last_move, self.auto_save):
            card.add_widget(row)
        content.add_widget(card)

        info = Card(size_hint_y=None, padding=[dp(14), dp(12)], spacing=dp(4))
        info.add_widget(text_label("本地数据", size=13, bold=True, height=dp(24)))
        self.info_label = text_label("", size=11, color=theme.SUB, height=dp(60),
                                     valign="top")
        info.add_widget(self.info_label)
        content.add_widget(info)

        save = FlatButton(text="保存设置", variant="primary", size_hint_y=None,
                          height=dp(48))
        save.bind(on_release=lambda *_: self._save())
        root.add_widget(save)

    def on_pre_enter(self, *args):
        cfg = self.app.config
        self.name_input.text = str(cfg.get("player_name", "棋手"))
        self.sound.active = bool(cfg.get("sound", True))
        self.animations.active = bool(cfg.get("animations", True))
        self.hints.active = bool(cfg.get("show_hints", True))
        self.last_move.active = bool(cfg.get("show_last_move", True))
        self.auto_save.active = bool(cfg.get("auto_save", True))
        try:
            total = len(self.app.store.list_records(limit=500))
        except Exception:
            total = 0
        self.info_label.text = (
            f"评分 {self.app.profile.rating} · 已对弈 {self.app.profile.games} 局\n"
            f"本地棋谱 {total} 局 · 数据仅保存在本机"
        )

    def _save(self):
        name = self.name_input.text.strip() or "棋手"
        cfg = self.app.config
        cfg.set("player_name", name)
        cfg.set("sound", bool(self.sound.active))
        cfg.set("animations", bool(self.animations.active))
        cfg.set("show_hints", bool(self.hints.active))
        cfg.set("show_last_move", bool(self.last_move.active))
        cfg.set("auto_save", bool(self.auto_save.active))
        cfg.save()
        for screen in self.app.sm.screens:
            if hasattr(screen, "apply_preferences"):
                screen.apply_preferences()
        self.app.show_message("设置已保存", "偏好设置会在新对局和下次启动时生效。",
                              on_close=self.app.go_home)
