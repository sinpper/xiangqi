"""移动端通用控件：圆角卡片、Win11 风格按钮、开关、弹层、标题栏。"""
from __future__ import annotations

from typing import Callable, Optional

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, ListProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.screenmanager import Screen
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from . import theme


def text_label(text, size=14, color=None, bold=False, height=None,
               halign="left", valign="middle"):
    lbl = Label(
        text=text, font_name=theme.FONT_NAME, font_size=sp(size),
        color=color or theme.TEXT, bold=bold, halign=halign, valign=valign,
    )
    if height is not None:
        lbl.size_hint_y = None
        lbl.height = height
    lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    return lbl


def text_input(**kwargs):
    """主题化单行输入框，去掉 Kivy 原生 3D 边框。"""
    kwargs.setdefault("multiline", False)
    kwargs.setdefault("font_name", theme.FONT_NAME)
    kwargs.setdefault("font_size", sp(14))
    kwargs.setdefault("foreground_color", theme.TEXT)
    kwargs.setdefault("background_color", theme.CARD_ALT)
    kwargs.setdefault("background_normal", "")
    kwargs.setdefault("background_active", "")
    kwargs.setdefault("cursor_color", theme.ACCENT)
    kwargs.setdefault("padding", [dp(12), dp(10), dp(12), dp(8)])
    kwargs.setdefault("size_hint_y", None)
    kwargs.setdefault("height", dp(44))
    return TextInput(**kwargs)


class BaseScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            self._bg_color = Color(*theme.BG)
            self._bg_rect = Rectangle()
        self.bind(pos=self._sync_bg, size=self._sync_bg)

    def _sync_bg(self, *_):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size


class Pill(Label):
    def __init__(self, text="", bg=None, fg=None, **kwargs):
        kwargs.setdefault("font_name", theme.FONT_NAME)
        kwargs.setdefault("font_size", sp(11))
        kwargs.setdefault("bold", True)
        kwargs.setdefault("color", fg or theme.ACCENT)
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("height", dp(24))
        super().__init__(text=text, **kwargs)
        self.bg = bg or theme.ACCENT_SOFT
        with self.canvas.before:
            self._fill = Color(*self.bg)
            self._rect = RoundedRectangle(radius=[dp(7)])
        self.bind(pos=self._sync, size=self._sync, texture_size=self._sync)
        self._sync()

    def _sync(self, *_):
        tw = max(dp(34), self.texture_size[0] + dp(16))
        if self.width != tw:
            self.width = tw
        self._rect.pos = self.pos
        self._rect.size = self.size
        self._fill.rgba = self.bg


class Card(BoxLayout):
    bg_color = ListProperty(theme.CARD)
    border_color = ListProperty(theme.BORDER)
    radius = NumericProperty(dp(16))
    shadow = BooleanProperty(True)
    border_width = NumericProperty(1)

    def __init__(self, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("padding", [dp(16), dp(16), dp(16), dp(16)])
        kwargs.setdefault("spacing", dp(10))
        super().__init__(**kwargs)
        with self.canvas.before:
            self._shadow_color = Color(0, 0, 0, 0.06)
            self._shadow = RoundedRectangle(radius=[self.radius])
            self._fill = Color(*self.bg_color)
            self._rect = RoundedRectangle(radius=[self.radius])
            self._line_color = Color(*self.border_color)
            self._line = Line(width=self.border_width)
        self.bind(pos=self._sync, size=self._sync, bg_color=self._sync,
                  border_color=self._sync, radius=self._sync, shadow=self._sync)
        self._sync()

    def _sync(self, *_):
        x, y = self.pos
        w, h = self.size
        self._fill.rgba = self.bg_color
        self._line_color.rgba = self.border_color
        self._shadow_color.rgba = (0, 0, 0, 0.055 if self.shadow else 0)
        self._shadow.pos = (x, y - dp(3))
        self._shadow.size = (w, h)
        self._shadow.radius = [self.radius]
        self._rect.pos = (x, y)
        self._rect.size = (w, h)
        self._rect.radius = [self.radius]
        self._line.rounded_rectangle = (x + 0.5, y + 0.5, w - 1, h - 1, self.radius)
        self._line.width = self.border_width


class FlatButton(Button):
    variant = StringProperty("secondary")

    def __init__(self, variant: str = "secondary", **kwargs):
        self.variant = variant
        kwargs.setdefault("background_normal", "")
        kwargs.setdefault("background_down", "")
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("font_name", theme.FONT_NAME)
        kwargs.setdefault("font_size", sp(15))
        kwargs.setdefault("bold", True)
        kwargs.setdefault("color", theme.TEXT)
        kwargs.setdefault("disabled_color", theme.MUTED)
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(46))
        kwargs.setdefault("halign", "center")
        kwargs.setdefault("valign", "middle")
        super().__init__(**kwargs)
        with self.canvas.before:
            self._fill = Color(*theme.CARD)
            self._rect = RoundedRectangle(radius=[dp(10)])
            self._edge = Color(*theme.BORDER)
            self._border = Line(width=1)
        self.bind(pos=self._sync, size=self._sync, state=self._sync,
                  disabled=self._sync, variant=self._sync)
        self._sync()

    def _colors(self):
        v = self.variant
        disabled = self.disabled
        pressed = self.state == "down"
        if disabled:
            return (theme.CARD_ALT, theme.MUTED, theme.BORDER, 0)
        if v == "primary":
            return (theme.ACCENT_DARK if pressed else theme.ACCENT, (1, 1, 1, 1), theme.ACCENT, 0)
        if v == "danger_primary":
            return (theme.DANGER, (1, 1, 1, 1), theme.DANGER, 0)
        if v == "soft":
            return (theme.ACCENT_SOFT, theme.ACCENT, theme.ACCENT_SOFT, 0)
        if v == "danger":
            return (theme.RED_SOFT, theme.DANGER, theme.RED_SOFT, 0)
        if v == "ghost":
            return ((0, 0, 0, 0), theme.ACCENT, (0, 0, 0, 0), 0)
        if v == "arrow":
            return (theme.ACCENT_SOFT, theme.ACCENT, theme.ACCENT_SOFT, 0)
        return (theme.CARD_ALT if pressed else theme.CARD, theme.TEXT, theme.BORDER, 1)

    def _sync(self, *_):
        fill, text, edge, border = self._colors()
        self.color = text
        self._fill.rgba = fill
        self._edge.rgba = edge
        x, y = self.pos
        w, h = self.size
        self._rect.pos = (x, y)
        self._rect.size = (w, h)
        self._rect.radius = [dp(10)]
        if border:
            self._border.rounded_rectangle = (x + 0.5, y + 0.5, w - 1, h - 1, dp(10))
            self._border.width = 1
        else:
            self._border.rounded_rectangle = (0, 0, 0, 0, 0)


class IconButton(FlatButton):
    def __init__(self, **kwargs):
        kwargs.setdefault("variant", "ghost")
        kwargs.setdefault("font_size", sp(22))
        kwargs.setdefault("size_hint_x", None)
        kwargs.setdefault("width", dp(44))
        super().__init__(**kwargs)


class Toggle(Widget):
    active = BooleanProperty(False)
    _knob = NumericProperty(0.0)

    def __init__(self, **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("width", dp(48))
        kwargs.setdefault("height", dp(28))
        super().__init__(**kwargs)
        with self.canvas.before:
            self._track = Color(*theme.BORDER)
            self._track_rect = RoundedRectangle(radius=[dp(14)])
            self._knob_color = Color(1, 1, 1, 1)
            self._knob_ellipse = Ellipse()
        self.bind(pos=self._sync, size=self._sync, active=self._toggle, _knob=self._sync)
        self._knob = 1.0 if self.active else 0.0
        self._sync()

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self.active = not self.active
            return True
        return super().on_touch_down(touch)

    def _toggle(self, *_):
        Animation(_knob=1.0 if self.active else 0.0, d=0.16,
                  t="in_out_cubic").start(self)

    def _sync(self, *_):
        x, y = self.pos
        w, h = self.size
        self._track_rect.pos = (x, y)
        self._track_rect.size = (w, h)
        self._track_rect.radius = [h / 2]
        self._track.rgba = theme.ACCENT if self.active else theme.BORDER
        d = h - dp(6)
        travel = max(0, w - d - dp(6))
        kx = x + dp(3) + travel * self._knob
        self._knob_ellipse.pos = (kx, y + dp(3))
        self._knob_ellipse.size = (d, d)


class ToggleRow(BoxLayout):
    active = BooleanProperty(False)
    title = StringProperty("")
    subtitle = StringProperty("")

    def __init__(self, title="", subtitle="", **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(58) if subtitle else dp(44))
        kwargs.setdefault("spacing", dp(10))
        super().__init__(**kwargs)
        self.title = title
        self.subtitle = subtitle
        self._labels = BoxLayout(orientation="vertical", spacing=dp(2))
        self._title_label = Label(
            text=title, font_name=theme.FONT_NAME, font_size=sp(15),
            color=theme.TEXT, bold=True, halign="left", valign="middle",
            size_hint_y=None, height=dp(24) if subtitle else dp(40),
        )
        self._title_label.bind(size=lambda w, s: setattr(w, "text_size", s))
        self._labels.add_widget(self._title_label)
        if subtitle:
            self._sub = Label(
                text=subtitle, font_name=theme.FONT_NAME, font_size=sp(11),
                color=theme.SUB, halign="left", valign="middle",
                size_hint_y=None, height=dp(22),
            )
            self._sub.bind(size=lambda w, s: setattr(w, "text_size", s))
            self._labels.add_widget(self._sub)
        self.add_widget(self._labels)
        self.switch = Toggle(active=self.active)
        self.add_widget(self.switch)
        self.switch.bind(active=self._on_switch)
        self.bind(active=self._sync_switch)

    def _on_switch(self, _w, value):
        self.active = value

    def _sync_switch(self, _w, value):
        if self.switch.active != value:
            self.switch.active = value


class ScreenHeader(BoxLayout):
    title = StringProperty("中国象棋")
    subtitle = StringProperty("")

    def __init__(self, title="中国象棋", subtitle="", on_back: Optional[Callable] = None,
                 action_text="", on_action: Optional[Callable] = None, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(64))
        kwargs.setdefault("padding", [dp(6), dp(3), dp(8), dp(3)])
        kwargs.setdefault("spacing", dp(4))
        super().__init__(**kwargs)
        self.title = title
        self.subtitle = subtitle
        self._back_cb = on_back
        self._action_cb = on_action
        self.back_btn = IconButton(text="‹", font_size=sp(28))
        self.back_btn.bind(on_release=self._back)
        if on_back is not None:
            self.add_widget(self.back_btn)
        text_box = BoxLayout(orientation="vertical", spacing=0)
        self.title_label = Label(
            text=title, font_name=theme.FONT_NAME, font_size=sp(20),
            color=theme.TEXT, bold=True, halign="left", valign="middle",
            size_hint_y=0.62,
        )
        self.title_label.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.sub_label = Label(
            text=subtitle, font_name=theme.FONT_NAME, font_size=sp(11),
            color=theme.SUB, halign="left", valign="middle",
            size_hint_y=0.38,
        )
        self.sub_label.bind(size=lambda w, s: setattr(w, "text_size", s))
        text_box.add_widget(self.title_label)
        text_box.add_widget(self.sub_label)
        self.add_widget(text_box)
        self.action_btn = FlatButton(
            text=action_text, variant="ghost", size_hint_x=None,
            width=dp(86), font_size=sp(13), opacity=1 if action_text else 0,
            disabled=not action_text,
        )
        self.action_btn.bind(on_release=self._action)
        self.add_widget(self.action_btn)

    def _back(self, *_):
        if self._back_cb:
            self._back_cb()

    def _action(self, *_):
        if self._action_cb:
            self._action_cb()

    def set_title(self, title: str, subtitle: str = ""):
        self.title = title
        self.subtitle = subtitle
        self.title_label.text = title
        self.sub_label.text = subtitle


class Sheet(ModalView):
    """无边框卡片式弹层，打开/关闭使用 0.16~0.18s 淡入淡出。"""

    def __init__(self, title="", subtitle="", height=dp(380), dismissable=True, **kwargs):
        kwargs.setdefault("size_hint", (1, 1))
        kwargs.setdefault("background_color", (0, 0, 0, 0.42))
        kwargs.setdefault("auto_dismiss", False)
        kwargs.setdefault("background", "")
        super().__init__(**kwargs)
        self.dismissable = dismissable
        self._closing = False
        self._body = FloatLayout()
        self.add_widget(self._body)
        width = min(Window.width * 0.92, dp(520))
        self.card = Card(
            orientation="vertical", size_hint=(None, None),
            width=width, height=height,
            pos_hint={"center_x": 0.5, "center_y": 0.5},
            padding=[dp(18), dp(14), dp(18), dp(16)], spacing=dp(10),
        )
        self._body.add_widget(self.card)
        self.header = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(50),
            spacing=dp(8),
        )
        text_box = BoxLayout(orientation="vertical", spacing=0)
        self.title_label = Label(
            text=title, font_name=theme.FONT_NAME, font_size=sp(20),
            bold=True, color=theme.TEXT, halign="left", valign="middle",
        )
        self.title_label.bind(size=lambda w, s: setattr(w, "text_size", s))
        text_box.add_widget(self.title_label)
        if subtitle:
            sub = Label(
                text=subtitle, font_name=theme.FONT_NAME, font_size=sp(11),
                color=theme.SUB, halign="left", valign="middle",
                size_hint_y=None, height=dp(18),
            )
            sub.bind(size=lambda w, s: setattr(w, "text_size", s))
            text_box.add_widget(sub)
        self.header.add_widget(text_box)
        close = IconButton(text="×", font_size=sp(22), width=dp(40), height=dp(40))
        close.bind(on_release=lambda *_: self.close())
        self.header.add_widget(close)
        self.card.add_widget(self.header)
        self.content = BoxLayout(orientation="vertical", spacing=dp(10))
        self.card.add_widget(self.content)
        self.footer = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(48),
            spacing=dp(10),
        )
        self.card.add_widget(self.footer)
        self.opacity = 0
        self.bind(on_open=self._appear)

    def _appear(self, *_):
        Animation(opacity=1, d=0.16, t="out_cubic").start(self)

    def add_footer_button(self, text, callback, variant="secondary"):
        b = FlatButton(text=text, variant=variant, size_hint=(1, 1))
        b.bind(on_release=lambda *_: callback())
        self.footer.add_widget(b)
        return b

    def close(self, *_):
        if self._closing:
            return
        self._closing = True
        Animation(opacity=0, d=0.14, t="in_cubic").start(self)
        Clock.schedule_once(lambda *_: self.dismiss(), 0.15)

    def on_touch_down(self, touch):
        if self.dismissable and self.collide_point(*touch.pos) and not self.card.collide_point(*touch.pos):
            self.close()
            return True
        return super().on_touch_down(touch)


class MessageSheet(Sheet):
    def __init__(self, title, message, detail="", confirm_text="知道了", on_confirm=None, **kwargs):
        super().__init__(title=title, height=dp(260), dismissable=True, **kwargs)
        body = Label(
            text=message, font_name=theme.FONT_NAME, font_size=sp(15),
            color=theme.TEXT, halign="left", valign="top",
            size_hint_y=None, height=dp(48),
        )
        body.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.content.add_widget(body)
        if detail:
            sub = Label(
                text=detail, font_name=theme.FONT_NAME, font_size=sp(12),
                color=theme.SUB, halign="left", valign="top",
                size_hint_y=None, height=dp(80),
            )
            sub.bind(size=lambda w, s: setattr(w, "text_size", s))
            self.content.add_widget(sub)
        self.add_footer_button(confirm_text, lambda: (on_confirm() if on_confirm else None, self.close()), "primary")


class ConfirmSheet(Sheet):
    def __init__(self, title, message, confirm_text="确定", cancel_text="取消",
                 on_confirm=None, dangerous=False, **kwargs):
        super().__init__(title=title, height=dp(246), dismissable=True, **kwargs)
        body = Label(
            text=message, font_name=theme.FONT_NAME, font_size=sp(14),
            color=theme.SUB, halign="left", valign="top",
            size_hint_y=None, height=dp(96),
        )
        body.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.content.add_widget(body)

        def _ok():
            self.close()
            if on_confirm:
                on_confirm()

        self.add_footer_button(cancel_text, self.close, "secondary")
        self.add_footer_button(confirm_text, _ok, "danger_primary" if dangerous else "primary").size_hint_x = 1.15
