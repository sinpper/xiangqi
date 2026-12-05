"""移动端联机设置与等待房间。"""
from __future__ import annotations

from typing import Optional

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.spinner import Spinner

from xiangqi.constants import BLACK, RED
from xiangqi.net import DEFAULT_PORT, NetworkError, NetworkSession, parse_address

from . import theme
from .common import FlatButton, Sheet, text_input, text_label


class Choice(FlatButton):
    def __init__(self, text, value, group, **kwargs):
        super().__init__(text=text, variant="secondary", **kwargs)
        self.value = value
        self.group = group

    def on_release(self):
        self.group.select(self.value)


class ChoiceGroup:
    def __init__(self, buttons, value, on_change=None):
        self.buttons = buttons
        self.value = value
        self.on_change = on_change

    def select(self, value):
        self.value = value
        for button in self.buttons:
            button.variant = "soft" if button.value == value else "secondary"
        if self.on_change:
            self.on_change(value)


class RoomWaitSheet(Sheet):
    def __init__(self, app, session: NetworkSession, on_cancel=None, **kwargs):
        super().__init__(title="联机房间", subtitle="等待连接", height=dp(330), **kwargs)
        self.app = app
        self.session = session
        self._on_cancel = on_cancel
        self.address_label = text_label("", size=15, bold=True, color=theme.ACCENT,
                                        height=dp(52), halign="center")
        self.content.add_widget(self.address_label)
        self.status_label = text_label("正在准备房间…", size=12, color=theme.SUB,
                                       height=dp(56), halign="center", valign="top")
        self.content.add_widget(self.status_label)
        self.error_label = text_label("", size=11, color=theme.DANGER,
                                      height=dp(48), halign="center", valign="top")
        self.content.add_widget(self.error_label)
        self.add_footer_button("取消", self.cancel, "secondary")

    def set_address(self, address: str, text: str = "在另一台设备上输入：",):
        self.address_label.text = f"{text}\n{address}"

    def set_status(self, text: str):
        self.status_label.text = text

    def set_error(self, text: str):
        self.error_label.text = text

    def cancel(self):
        if self._on_cancel:
            self._on_cancel()
        else:
            self.session.close(notify=True)
        self.close()


class OnlineSetupSheet(Sheet):
    def __init__(self, app, **kwargs):
        super().__init__(title="真人对战", subtitle="局域网连接，两台设备需在同一网络",
                         height=dp(470), **kwargs)
        self.app = app
        self.session: Optional[NetworkSession] = None
        self.wait: Optional[RoomWaitSheet] = None
        body = self.content
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(46),
                        spacing=dp(8))
        self.host_choice = Choice("创建房间", "host", None)
        self.join_choice = Choice("连接服务器", "join", None)
        group = ChoiceGroup([self.host_choice, self.join_choice], "host",
                            on_change=lambda *_: self._sync_boxes())
        for button in (self.host_choice, self.join_choice):
            button.group = group
            row.add_widget(button)
        self.group = group
        group.select("host")
        body.add_widget(row)

        body.add_widget(text_label("你的昵称", size=12, bold=True, height=dp(22)))
        self.name_input = text_input(
            text=str(app.config.get("player_name", "棋手")), height=dp(42),
        )
        body.add_widget(self.name_input)

        self.host_box = BoxLayout(orientation="vertical", spacing=dp(4),
                                  size_hint_y=None, height=dp(142))
        body.add_widget(self.host_box)
        self.host_box.add_widget(text_label("房间端口", size=12, bold=True, height=dp(22)))
        self.port_input = text_input(
            text=str(app.config.get("online_port", DEFAULT_PORT) or DEFAULT_PORT),
            input_filter="int", height=dp(42),
        )
        self.host_box.add_widget(self.port_input)
        self.host_box.add_widget(text_label("房主执色", size=12, bold=True, height=dp(22)))
        self.side_spinner = Spinner(
            text="随机分配", values=["随机分配", "我执红", "我执黑"],
            font_name=theme.FONT_NAME, font_size=sp(13),
            background_normal="", background_color=theme.CARD_ALT, color=theme.TEXT,
            size_hint_y=None, height=dp(42),
        )
        self.host_box.add_widget(self.side_spinner)

        self.join_box = BoxLayout(orientation="vertical", spacing=dp(4),
                                  size_hint_y=None, height=dp(104))
        body.add_widget(self.join_box)
        self.join_box.add_widget(text_label("服务器地址", size=12, bold=True, height=dp(22)))
        self.address_input = text_input(
            text=str(app.config.get("online_last_address", "")),
            hint_text="例如 192.168.1.10:8765", height=dp(42),
        )
        self.join_box.add_widget(self.address_input)
        self.join_box.add_widget(text_label("地址可在房主「创建房间」界面看到。", size=10,
                                            color=theme.MUTED, height=dp(34),
                                            valign="top"))
        self._sync_boxes()

        self.add_footer_button("取消", self.close, "ghost")
        self.add_footer_button("继续", self._continue, "primary")

    def _sync_boxes(self, *_):
        if not hasattr(self, "host_box") or not hasattr(self, "join_box"):
            return
        host = self.group.value == "host"
        self.host_box.disabled = not host
        self.host_box.opacity = 1 if host else 0
        self.host_box.height = dp(142) if host else 0
        self.join_box.disabled = host
        self.join_box.opacity = 0 if host else 1
        self.join_box.height = 0 if host else dp(104)

    def on_touch_down(self, touch):
        # Choice 按钮自己处理；其余交给 Sheet
        return super().on_touch_down(touch)

    def _continue(self):
        host = self.group.value == "host"
        name = self.name_input.text.strip() or "棋手"
        if host:
            try:
                port = int(self.port_input.text.strip() or DEFAULT_PORT)
                if not (1024 <= port <= 65535):
                    raise ValueError
            except ValueError:
                self.app.toast("端口需在 1024–65535 之间")
                return
            side_text = self.side_spinner.text
            side = None if side_text == "随机分配" else (RED if side_text == "我执红" else BLACK)
            self._start_host(name, port, side)
        else:
            try:
                host_addr, port = parse_address(self.address_input.text)
            except NetworkError as exc:
                self.app.toast(str(exc))
                return
            self._start_join(name, host_addr, port)

    def _new_session(self) -> NetworkSession:
        session = NetworkSession()
        self.session = session
        return session

    def _open_wait(self, session):
        self.close()
        self.wait = RoomWaitSheet(
            self.app, session,
            on_cancel=lambda: (session.close(notify=True), self.app.go_home()),
        )
        self.wait.open()

    def _start_host(self, name, port, side):
        session = self._new_session()
        session.peer_joined = lambda peer: Clock.schedule_once(
            lambda *_: self._host_peer(peer), 0)
        session.error = lambda message: Clock.schedule_once(
            lambda *_: self._on_error(message), 0)
        self._open_wait(session)
        self._host_side = side
        try:
            address = session.start_host(name, port)
        except NetworkError as exc:
            self.wait.set_error(str(exc))
            return
        self.wait.set_address(address)
        self.wait.set_status("等待另一台设备连接…")
        self.app.config.set("online_port", port)
        self.app.config.save()

    def _start_join(self, name, host_addr, port):
        session = self._new_session()
        session.game_started = lambda payload: Clock.schedule_once(
            lambda *_: self._guest_started(payload), 0)
        session.error = lambda message: Clock.schedule_once(
            lambda *_: self._on_error(message), 0)
        self._open_wait(session)
        self.wait.set_address(f"{host_addr}:{port}", "正在连接房主：")
        self.wait.set_status("正在建立连接…")
        self.app.config.set("online_last_address", f"{host_addr}:{port}")
        self.app.config.save()
        session.connect_to(host_addr, port, name)

    def _host_peer(self, peer):
        if self.session is None or self.wait is None:
            return
        self.wait.set_status(f"{peer} 已加入，正在开始对局…")
        try:
            payload = self.session.start_game(getattr(self, "_host_side", None))
        except NetworkError as exc:
            self.wait.set_error(str(exc))
            return
        self.wait.close()
        self.app.start_human_game(payload, self.session)

    def _guest_started(self, payload):
        if self.wait is not None:
            self.wait.close()
        self.app.start_human_game(payload, self.session)

    def _on_error(self, message):
        if self.wait is not None and self.wait._is_open:
            self.wait.set_error(str(message))
        else:
            self.app.toast(str(message))
