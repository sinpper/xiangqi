"""首页：选择人机对战 / 真人对战。"""
from __future__ import annotations

from typing import Callable

from kivy.graphics import Color, Ellipse, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from . import theme
from .common import BaseScreen, Card, FlatButton, Pill, text_label


class Glyph(Label):
    def __init__(self, text="AI", color=None, bg=None, **kwargs):
        kwargs.setdefault("font_name", theme.FONT_NAME)
        kwargs.setdefault("font_size", sp(17))
        kwargs.setdefault("bold", True)
        kwargs.setdefault("color", color or theme.ACCENT)
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("size", (dp(52), dp(52)))
        super().__init__(text=text, **kwargs)
        self.bg = bg or theme.ACCENT_SOFT
        with self.canvas.before:
            self._fill = Color(*self.bg)
            self._circle = Ellipse()
        self.bind(pos=self._sync, size=self._sync)
        self._sync()

    def _sync(self, *_):
        self._fill.rgba = self.bg
        self._circle.pos = self.pos
        self._circle.size = self.size


class ModeCard(Card):
    def __init__(self, glyph, title, description, tag, on_press: Callable,
                 accent=None, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(142))
        kwargs.setdefault("padding", [dp(14), dp(14), dp(12), dp(14)])
        kwargs.setdefault("spacing", dp(12))
        super().__init__(**kwargs)
        self.callback = on_press
        accent = accent or theme.ACCENT
        self.add_widget(Glyph(glyph, color=accent,
                              bg=theme.ACCENT_SOFT if accent == theme.ACCENT else theme.RED_SOFT))
        mid = BoxLayout(orientation="vertical", spacing=dp(4))
        mid.add_widget(text_label(title, size=19, bold=True, height=dp(28)))
        desc = text_label(description, size=12, color=theme.SUB, height=dp(40),
                          valign="top")
        mid.add_widget(desc)
        tag_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(24),
                            spacing=dp(6))
        tag_row.add_widget(Pill(tag, bg=theme.CARD_ALT, fg=theme.SUB))
        mid.add_widget(tag_row)
        self.add_widget(mid)
        arrow = Label(text="›", font_name=theme.FONT_NAME, font_size=sp(28),
                      color=theme.MUTED, size_hint=(None, 1), width=dp(22),
                      halign="center", valign="middle")
        self.add_widget(arrow)

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            if self.callback:
                self.callback()
            return True
        return super().on_touch_down(touch)


class HomeScreen(BaseScreen):
    def __init__(self, app, **kwargs):
        super().__init__(name="home", **kwargs)
        self.app = app
        root = BoxLayout(orientation="vertical", padding=[dp(16), dp(12), dp(16), dp(12)],
                         spacing=dp(10))
        self.add_widget(root)

        header = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(56),
                           spacing=dp(10))
        brand = Label(text="帅", font_name=theme.FONT_NAME, font_size=sp(24),
                      bold=True, color=(1, 1, 1, 1), size_hint=(None, None),
                      size=(dp(44), dp(44)))
        with brand.canvas.before:
            self._brand_bg = Color(*theme.ACCENT)
            self._brand_rect = RoundedRectangle(radius=[dp(13)])
        brand.bind(pos=lambda w, *_: setattr(self._brand_rect, "pos", w.pos),
                   size=lambda w, *_: setattr(self._brand_rect, "size", w.size))
        header.add_widget(brand)
        brand_box = BoxLayout(orientation="vertical", spacing=0)
        brand_box.add_widget(text_label("中国象棋", size=22, bold=True, height=dp(30)))
        brand_box.add_widget(text_label("人机 · 联机 · 本地棋谱", size=11,
                                        color=theme.SUB, height=dp(18)))
        header.add_widget(brand_box)
        settings = FlatButton(text="设置", variant="ghost", size_hint_x=None,
                              width=dp(64), font_size=sp(12))
        settings.bind(on_release=lambda *_: app.open_settings())
        header.add_widget(settings)
        root.add_widget(header)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(3))
        content = BoxLayout(orientation="vertical", spacing=dp(10), size_hint_y=None)
        content.bind(minimum_height=content.setter("height"))
        scroll.add_widget(content)
        root.add_widget(scroll)

        hero = Card(size_hint_y=None, height=dp(116), padding=[dp(18), dp(16)])
        hero.add_widget(text_label("楚河汉界，落子无悔", size=22, bold=True, height=dp(32)))
        hero.add_widget(text_label("从一盘棋开始，和电脑过招，或与朋友隔空对弈。",
                                   size=12, color=theme.SUB, height=dp(36), valign="top"))
        hero.add_widget(text_label("本地记录 · 自动强度 · 逐手复盘", size=11,
                                   color=theme.ACCENT, height=dp(20)))
        content.add_widget(hero)

        content.add_widget(text_label("开始对局", size=13, color=theme.SUB,
                                      bold=True, height=dp(24)))
        ai = ModeCard("AI", "人机对战",
                      "选择执红、执黑或随机，电脑强度可自动匹配。",
                      "6 档强度 · auto", lambda: app.open_new_game(), theme.ACCENT)
        content.add_widget(ai)
        human = ModeCard("双", "真人对战",
                         "同一局域网创建房间，或输入地址加入好友。",
                         "局域网 · 随机执色", lambda: app.open_online_setup(), theme.RED)
        content.add_widget(human)

        content.add_widget(text_label("本机", size=13, color=theme.SUB,
                                      bold=True, height=dp(24)))
        quick = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(54),
                          spacing=dp(10))
        records = FlatButton(text="棋谱记录", variant="secondary")
        records.bind(on_release=lambda *_: app.open_records())
        quick.add_widget(records)
        settings2 = FlatButton(text="偏好设置", variant="secondary")
        settings2.bind(on_release=lambda *_: app.open_settings())
        quick.add_widget(settings2)
        content.add_widget(quick)

        self.footer = text_label("中国象棋 · 移动版 1.0.0", size=10, color=theme.MUTED,
                                 height=dp(26), halign="center")
        content.add_widget(self.footer)

    def on_pre_enter(self, *args):
        try:
            count = len(self.app.store.list_records(limit=500))
        except Exception:
            count = 0
        self.footer.text = f"中国象棋 · 移动版 1.0.0   ·   本地棋谱 {count} 局"
