"""移动端人机开局设置。"""
from __future__ import annotations

import random
from typing import Callable

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.spinner import Spinner

from xiangqi.ai import difficulty
from xiangqi.constants import BLACK, RED

from . import theme
from .common import FlatButton, Sheet, text_label


def _level_text(level: int) -> str:
    d = difficulty(level)
    return f"{level} {d.name} · 评分 {d.rating}"


class ChoiceButton(FlatButton):
    def __init__(self, text, value, group, **kwargs):
        super().__init__(text=text, variant="secondary", **kwargs)
        self.value = value
        self.group = group

    def on_release(self):
        if self.group:
            self.group.select(self.value)


class SideGroup:
    def __init__(self, buttons):
        self.buttons = buttons
        self.value = RED

    def select(self, value):
        self.value = value
        for button in self.buttons:
            button.variant = "soft" if button.value == value else "secondary"


class NewGameSheet(Sheet):
    def __init__(self, app, on_start: Callable, **kwargs):
        super().__init__(title="创建对局", subtitle="人机对战，或切换到局域网真人对战",
                         height=dp(430), **kwargs)
        self.app = app
        self.on_start = on_start
        body = self.content

        body.add_widget(text_label("执子", size=13, bold=True, height=dp(24)))
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(48),
                        spacing=dp(8))
        buttons = [
            ChoiceButton("执红 · 先手", RED, None),
            ChoiceButton("执黑 · 后手", BLACK, None),
            ChoiceButton("随机分配", "random", None),
        ]
        group = SideGroup(buttons)
        for button in buttons:
            button.group = group
            row.add_widget(button)
        self.side_group = group
        group.select(RED)
        body.add_widget(row)
        self.side_hint = text_label("你执红先手。", size=11, color=theme.SUB,
                                    height=dp(20))
        body.add_widget(self.side_hint)

        body.add_widget(text_label("电脑强度", size=13, bold=True, height=dp(24)))
        values = ["自动 · 按近期表现匹配"] + [_level_text(i) for i in range(1, 7)]
        self.level_spinner = Spinner(
            text=values[0], values=values, font_name=theme.FONT_NAME,
            font_size=sp(13), background_normal="", background_down="",
            background_color=theme.CARD, color=theme.TEXT,
            size_hint_y=None, height=dp(46),
        )
        self.level_spinner.bind(text=self._on_level)
        body.add_widget(self.level_spinner)
        self.level_hint = text_label("", size=11, color=theme.SUB, height=dp(36),
                                     valign="top")
        body.add_widget(self.level_hint)
        self._on_level()

        online = FlatButton(text="切换到真人对战", variant="ghost",
                            size_hint_y=None, height=dp(38))
        online.bind(on_release=lambda *_: self._open_online())
        body.add_widget(online)

        self.add_footer_button("取消", self.close, "ghost")
        self.add_footer_button("开始对局", self._start, "primary")

    def _open_online(self):
        self.close()
        Clock.schedule_once(lambda *_: self.app.open_online_setup(), 0)

    def _selected_level(self) -> int:
        first = self.level_spinner.text.split(" ", 1)[0]
        try:
            return int(first)
        except ValueError:
            return 0

    def _on_level(self, *_):
        level = self._selected_level()
        if level == 0:
            auto = self.app.profile.auto_level()
            self.level_hint.text = f"自动匹配当前约 Lv.{auto} · 对局后按模型调整"
        else:
            self.level_hint.text = difficulty(level).description

    def _start(self):
        side = self.side_group.value
        if side == "random":
            side = random.choice((RED, BLACK))
        level = self._selected_level()
        auto = level == 0
        if auto:
            level = self.app.profile.auto_level()
        self.close()
        self.on_start(side, level, auto)
