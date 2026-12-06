"""对局、设置、棋谱与结算对话框。"""
from __future__ import annotations

import random
from datetime import datetime
from typing import Any, Dict, List, Optional

from PyQt5.QtCore import (
    QEasingCurve, QPoint, QPropertyAnimation, Qt, QTimer, pyqtSignal,
)
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QDialog, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QSpinBox,
    QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
    QAbstractItemView,
)

from ..ai import DIFFICULTIES, difficulty
from ..config import Config
from ..constants import BLACK, RED
from ..history import HistoryStore, Profile
from ..network import DEFAULT_PORT, NetworkError, parse_address
from .theme import ACCENT, GREEN, MUTED, RED as THEME_RED, SUBTEXT, TEXT, make_shadow, ui_font
from .widgets import ToggleSwitch, fade_in_widget


class DialogHeader(QWidget):
    def __init__(self, title: str, subtitle: str, parent=None):
        super().__init__(parent)
        self.setFixedHeight(42)
        self._drag_offset: Optional[QPoint] = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        text_col = QVBoxLayout()
        text_col.setSpacing(1)
        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("H2")
        self.subtitle_label = QLabel(subtitle, self)
        self.subtitle_label.setObjectName("Sub")
        self.subtitle_label.setVisible(bool(subtitle))
        text_col.addWidget(self.title_label)
        text_col.addWidget(self.subtitle_label)
        layout.addLayout(text_col, 1)
        from .widgets import WindowButton

        self.close_btn = WindowButton("close", self)
        layout.addWidget(self.close_btn, 0, Qt.AlignTop)
        for label in (self.title_label, self.subtitle_label):
            label.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPos() - self.window().frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.window().move(event.globalPos() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)


class BaseDialog(QDialog):
    def __init__(self, title: str, subtitle: str = "", parent=None, width: int = 540):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedWidth(width)
        self._centered = False
        self._appear_anim: Optional[QPropertyAnimation] = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        self.card = QFrame(self)
        self.card.setObjectName("Card")
        outer.addWidget(self.card)
        shadow = make_shadow(self.card, 48, 12, 72)
        shadow.setEnabled(True)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(24, 17, 24, 20)
        card_layout.setSpacing(10)
        self.header = DialogHeader(title, subtitle, self.card)
        self.header.close_btn.clicked.connect(self.reject)
        card_layout.addWidget(self.header)
        divider = QFrame(self.card)
        divider.setObjectName("Divider")
        divider.setFixedHeight(1)
        card_layout.addWidget(divider)

        self.content_layout = QVBoxLayout()
        self.content_layout.setContentsMargins(0, 10, 0, 2)
        self.content_layout.setSpacing(12)
        card_layout.addLayout(self.content_layout)

        self.footer_layout = QHBoxLayout()
        self.footer_layout.setContentsMargins(0, 10, 0, 0)
        self.footer_layout.setSpacing(8)
        self.footer_layout.addStretch(1)
        card_layout.addLayout(self.footer_layout)

    def add_footer_button(self, text: str, kind: str, callback, min_width: int = 88) -> QPushButton:
        button = QPushButton(text, self.card)
        button.setObjectName(kind)
        button.setCursor(Qt.PointingHandCursor)
        button.setMinimumWidth(min_width)
        button.clicked.connect(callback)
        self.footer_layout.addWidget(button)
        return button

    def finish_layout(self):
        self.adjustSize()
        self.setFixedHeight(self.sizeHint().height())

    def showEvent(self, event):
        first_show = self._appear_anim is None
        if first_show and QApplication.platformName() != "offscreen":
            self.setWindowOpacity(0.0)
        super().showEvent(event)
        if not self._centered:
            self.center_on_parent()
            self._centered = True
        if first_show and QApplication.platformName() != "offscreen":
            anim = QPropertyAnimation(self, b"windowOpacity", self)
            anim.setDuration(170)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            self._appear_anim = anim
            anim.start()

    def center_on_parent(self):
        parent = self.parentWidget()
        if parent is not None:
            geo = parent.window().frameGeometry()
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + (geo.height() - self.height()) // 2
            screen = parent.window().screen()
            if screen is not None:
                avail = screen.availableGeometry()
                x = max(avail.left() + 12, min(x, avail.right() - self.width() - 12))
                y = max(avail.top() + 12, min(y, avail.bottom() - self.height() - 12))
            self.move(x, y)
        else:
            screen = self.screen()
            if screen is not None:
                avail = screen.availableGeometry()
                self.move(avail.center().x() - self.width() // 2,
                          avail.center().y() - self.height() // 2)


class MessageDialog(BaseDialog):
    def __init__(self, title: str, message: str, detail: str = "",
                 confirm_text: str = "确定", danger: bool = False,
                 show_cancel: bool = True, parent=None):
        super().__init__(title, "", parent, width=480)
        msg = QLabel(message, self.card)
        msg.setObjectName("CardTitle")
        msg.setWordWrap(True)
        self.content_layout.addWidget(msg)
        if detail:
            detail_label = QLabel(detail, self.card)
            detail_label.setObjectName("Sub")
            detail_label.setWordWrap(True)
            self.content_layout.addWidget(detail_label)
        self.content_layout.addSpacing(4)
        if show_cancel:
            self.add_footer_button("取消", "Secondary", self.reject, 78)
        self.add_footer_button(
            confirm_text, "DangerPrimary" if danger else "Primary", self.accept, 88
        )
        self.finish_layout()

    @classmethod
    def confirm(cls, parent, title: str, message: str, detail: str = "",
                confirm_text: str = "确定", danger: bool = False) -> bool:
        dialog = cls(title, message, detail, confirm_text, danger, True, parent)
        return dialog.exec_() == QDialog.Accepted


class ModeCard(QFrame):
    """开局模式选择卡片。"""

    clicked = pyqtSignal(str)

    def __init__(self, mode: str, title: str, subtitle: str, glyph: str, parent=None):
        super().__init__(parent)
        self.mode = mode
        self.setObjectName("ModeCard")
        self.setProperty("selected", False)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(104)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)
        icon = QLabel(glyph, self)
        icon.setObjectName("ModeGlyph")
        icon.setAlignment(Qt.AlignCenter)
        icon.setFixedSize(46, 46)
        layout.addWidget(icon, 0, Qt.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(3)
        title_label = QLabel(title, self)
        title_label.setObjectName("H2")
        subtitle_label = QLabel(subtitle, self)
        subtitle_label.setObjectName("Sub")
        subtitle_label.setWordWrap(True)
        text.addWidget(title_label)
        text.addWidget(subtitle_label)
        text.addStretch(1)
        layout.addLayout(text, 1)
        self._labels = (icon, title_label, subtitle_label)
        for label in self._labels:
            label.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_selected(self, selected: bool):
        self.setProperty("selected", bool(selected))
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.mode)
        super().mouseReleaseEvent(event)


class StartModeDialog(BaseDialog):
    """启动时选择人机对战或真人对战。"""

    def __init__(self, parent=None):
        super().__init__("开始对局", "选择对战方式", parent, width=620)
        self.mode = "ai"

        row = QHBoxLayout()
        row.setSpacing(12)
        self.ai_card = ModeCard(
            "ai", "人机对战", "与电脑对弈，可选择执子与强度", "AI", self.card
        )
        self.human_card = ModeCard(
            "human", "真人对战", "局域网联机，创建房间或连接好友", "双", self.card
        )
        row.addWidget(self.ai_card, 1)
        row.addWidget(self.human_card, 1)
        self.content_layout.addLayout(row)
        self.note = QLabel("真人对战需要两台电脑处于同一局域网。", self.card)
        self.note.setObjectName("Sub")
        self.content_layout.addWidget(self.note)

        self.ai_card.clicked.connect(self._select)
        self.human_card.clicked.connect(self._select)
        self._select("ai")

        self.add_footer_button("退出", "Secondary", self.reject, 78)
        self.add_footer_button("继续", "Primary", self.accept, 88)
        self.finish_layout()

    def _select(self, mode: str):
        self.mode = "human" if mode == "human" else "ai"
        self.ai_card.set_selected(self.mode == "ai")
        self.human_card.set_selected(self.mode == "human")


class NewGameDialog(BaseDialog):
    """创建对局：人机设置或切换到真人联机。"""

    def __init__(self, config: Config, auto_level: int, rating: int, parent=None):
        super().__init__("创建对局", "人机对战，或切换到局域网真人对战", parent, width=560)
        self.config = config
        self._auto_level = max(1, min(6, int(auto_level)))
        self._manual_level = max(1, min(6, int(config.get("difficulty", 3))))
        self._rating = int(rating)
        self._random_side = random.choice((RED, BLACK))
        self.mode = "ai"

        mode_title = QLabel("对战方式", self.card)
        mode_title.setObjectName("CardTitle")
        self.content_layout.addWidget(mode_title)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(8)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.ai_btn = QPushButton("人机对战", self.card)
        self.human_btn = QPushButton("真人对战", self.card)
        for index, button in enumerate((self.ai_btn, self.human_btn)):
            button.setObjectName("Choice")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            self.mode_group.addButton(button, index)
            mode_row.addWidget(button, 1)
        self.ai_btn.setChecked(True)
        self.content_layout.addLayout(mode_row)

        self.ai_options = QWidget(self.card)
        ai_layout = QVBoxLayout(self.ai_options)
        ai_layout.setContentsMargins(0, 0, 0, 0)
        ai_layout.setSpacing(12)

        side_title = QLabel("执子", self.card)
        side_title.setObjectName("CardTitle")
        ai_layout.addWidget(side_title)

        side_row = QHBoxLayout()
        side_row.setSpacing(8)
        self.side_group = QButtonGroup(self)
        self.side_group.setExclusive(True)
        self.red_btn = QPushButton("执红 · 先手", self.card)
        self.black_btn = QPushButton("执黑 · 后手", self.card)
        self.random_btn = QPushButton("随机分配", self.card)
        for index, button in enumerate((self.red_btn, self.black_btn, self.random_btn)):
            button.setObjectName("Choice")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            self.side_group.addButton(button, index)
            side_row.addWidget(button, 1)
        ai_layout.addLayout(side_row)
        self.side_detail = QLabel("", self.card)
        self.side_detail.setObjectName("Sub")
        ai_layout.addWidget(self.side_detail)

        level_head = QHBoxLayout()
        level_title = QLabel("电脑强度", self.card)
        level_title.setObjectName("CardTitle")
        level_head.addWidget(level_title)
        level_head.addStretch(1)
        level_head.addWidget(QLabel("自动选项会随战绩调整", self.card))
        ai_layout.addLayout(level_head)

        self.level_combo = QComboBox(self.card)
        self.level_combo.addItem("自动 · 按近期表现匹配", 0)
        for level in sorted(DIFFICULTIES):
            item = DIFFICULTIES[level]
            self.level_combo.addItem(f"{item.level}  {item.name}", item.level)
        self.level_combo.setMinimumHeight(38)
        ai_layout.addWidget(self.level_combo)

        self.level_detail = QLabel("", self.card)
        self.level_detail.setObjectName("Sub")
        self.level_detail.setWordWrap(True)
        ai_layout.addWidget(self.level_detail)
        self.content_layout.addWidget(self.ai_options)

        self.human_note = QLabel(
            "真人对战将在下一步创建房间或连接服务器；"
            "执色由房主分配，对局不计入人机评分。",
            self.card,
        )
        self.human_note.setObjectName("Sub")
        self.human_note.setWordWrap(True)
        self.human_note.hide()
        self.content_layout.addWidget(self.human_note)

        self.add_footer_button("取消", "Secondary", self.reject, 78)
        self._start_btn = self.add_footer_button("开始对局", "Primary", self.accept, 100)

        pref = str(config.get("player_side", "red"))
        checked = {"black": 1, "random": 2}.get(pref, 0)
        self.side_group.button(checked).setChecked(True)
        auto_on = bool(config.get("auto_strength", False))
        index = self.level_combo.findData(0 if auto_on else self._manual_level)
        self.level_combo.setCurrentIndex(max(0, index))
        self.side_group.buttonClicked.connect(self._on_side_changed)
        self.level_combo.currentIndexChanged.connect(self._on_level_changed)
        self.mode_group.buttonClicked.connect(self._on_mode_changed)
        self._on_side_changed()
        self._on_level_changed()
        self._on_mode_changed()
        self.finish_layout()

    def _on_mode_changed(self, *args):
        self.mode = "human" if self.human_btn.isChecked() else "ai"
        ai_mode = self.mode == "ai"
        self.ai_options.setVisible(ai_mode)
        self.human_note.setVisible(not ai_mode)
        self._start_btn.setText("开始对局" if ai_mode else "下一步")
        if ai_mode:
            self._on_side_changed()
            self._on_level_changed()
        self._fit_height()

    def _fit_height(self):
        if not self.isVisible():
            return
        self.setMinimumHeight(0)
        self.setMaximumHeight(16777215)
        self.layout().activate()
        self.adjustSize()
        self.setFixedHeight(self.sizeHint().height())

    def _on_side_changed(self, *args):
        choice = self.side_choice
        if choice == "random":
            self.side_detail.setText("开局时随机分配执红或执黑。")
        elif choice == "black":
            self.side_detail.setText("你执黑后手，电脑先走。")
        else:
            self.side_detail.setText("你执红先手。")

    def _on_level_changed(self, *args):
        if self.auto_mode:
            name = difficulty(self._auto_level).name
            self.level_detail.setText(
                f"当前评分 {self._rating}，下一局预计 Lv.{self._auto_level} {name}；"
                "结束后根据最新表现自动调整。"
            )
        else:
            item = difficulty(self.level)
            self.level_detail.setText(f"Lv.{item.level} {item.name}：{item.description}")

    @property
    def side_choice(self) -> str:
        checked = self.side_group.checkedId()
        return "black" if checked == 1 else "random" if checked == 2 else "red"

    @property
    def player_side(self) -> int:
        choice = self.side_choice
        if choice == "random":
            return self._random_side
        return BLACK if choice == "black" else RED

    @property
    def auto_mode(self) -> bool:
        return int(self.level_combo.currentData() or 0) == 0

    @property
    def level(self) -> int:
        if self.auto_mode:
            return self._auto_level
        return int(self.level_combo.currentData() or self._manual_level)


class OnlineSetupDialog(BaseDialog):
    """创建房间或连接服务器。"""

    def __init__(self, config: Config, parent=None):
        super().__init__("真人对战", "局域网联机 · 一台电脑创建房间，另一台连接", parent, width=580)
        self.config = config
        self.action = "host"
        self._join_host = "127.0.0.1"
        self._join_port = DEFAULT_PORT

        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.action_group = QButtonGroup(self)
        self.action_group.setExclusive(True)
        self.host_btn = QPushButton("创建房间", self.card)
        self.join_btn = QPushButton("连接服务器", self.card)
        for index, button in enumerate((self.host_btn, self.join_btn)):
            button.setObjectName("Choice")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            self.action_group.addButton(button, index)
            action_row.addWidget(button, 1)
        self.host_btn.setChecked(True)
        self.content_layout.addLayout(action_row)

        name_row = QWidget(self.card)
        name_layout = QHBoxLayout(name_row)
        name_layout.setContentsMargins(0, 0, 0, 0)
        name_label = QLabel("你的昵称", name_row)
        name_label.setObjectName("CardTitle")
        name_layout.addWidget(name_label)
        name_layout.addStretch(1)
        self.name_edit = QLineEdit(name_row)
        self.name_edit.setMaxLength(20)
        self.name_edit.setFixedWidth(240)
        self.name_edit.setText(str(config.get("player_name", "棋手")))
        name_layout.addWidget(self.name_edit)
        self.content_layout.addWidget(name_row)

        self.stack = QStackedWidget(self.card)
        self.stack.setFixedHeight(146)
        self.stack.addWidget(self._build_host_page())
        self.stack.addWidget(self._build_join_page())
        self.content_layout.addWidget(self.stack)

        self.error_label = QLabel("", self.card)
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet(f"color: {THEME_RED};")
        self.error_label.hide()
        self.content_layout.addWidget(self.error_label)

        self.add_footer_button("取消", "Secondary", self.reject, 78)
        self.next_btn = self.add_footer_button("创建房间", "Primary", self._validate, 100)

        self.host_btn.clicked.connect(lambda: self._switch(0))
        self.join_btn.clicked.connect(lambda: self._switch(1))
        self.finish_layout()

    def _build_host_page(self) -> QWidget:
        page = QWidget(self.card)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(9)

        port_row = QWidget(page)
        port_layout = QHBoxLayout(port_row)
        port_layout.setContentsMargins(0, 0, 0, 0)
        port_label = QLabel("房间端口", port_row)
        port_label.setObjectName("CardTitle")
        port_layout.addWidget(port_label)
        port_layout.addStretch(1)
        self.port_spin = QSpinBox(port_row)
        self.port_spin.setRange(1024, 65535)
        self.port_spin.setValue(int(self.config.get("online_port", DEFAULT_PORT)))
        self.port_spin.setFixedWidth(120)
        port_layout.addWidget(self.port_spin)
        layout.addWidget(port_row)

        color_row = QWidget(page)
        color_layout = QHBoxLayout(color_row)
        color_layout.setContentsMargins(0, 0, 0, 0)
        color_label = QLabel("执子分配", color_row)
        color_label.setObjectName("CardTitle")
        color_layout.addWidget(color_label)
        color_layout.addStretch(1)
        self.color_combo = QComboBox(color_row)
        self.color_combo.addItem("随机分配（推荐）", "random")
        self.color_combo.addItem("我执红 · 先手", "red")
        self.color_combo.addItem("我执黑 · 后手", "black")
        self.color_combo.setFixedWidth(200)
        color_layout.addWidget(self.color_combo)
        layout.addWidget(color_row)

        note = QLabel("房主可手动指定执色；连接方由房主分配。", page)
        note.setObjectName("Sub")
        note.setWordWrap(True)
        layout.addWidget(note)
        return page

    def _build_join_page(self) -> QWidget:
        page = QWidget(self.card)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(9)
        address_row = QWidget(page)
        address_layout = QHBoxLayout(address_row)
        address_layout.setContentsMargins(0, 0, 0, 0)
        address_label = QLabel("服务器地址", address_row)
        address_label.setObjectName("CardTitle")
        address_layout.addWidget(address_label)
        address_layout.addStretch(1)
        self.address_edit = QLineEdit(address_row)
        self.address_edit.setPlaceholderText("例如 192.168.1.10:8765")
        self.address_edit.setFixedWidth(240)
        address_layout.addWidget(self.address_edit)
        layout.addWidget(address_row)
        note = QLabel(
            "在房主电脑的「创建房间」界面可看到局域网地址，输入后连接。",
            page,
        )
        note.setObjectName("Sub")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch(1)
        return page

    def _switch(self, index: int):
        self.action = "host" if index == 0 else "join"
        self.stack.setCurrentIndex(index)
        self.next_btn.setText("创建房间" if index == 0 else "连接服务器")
        fade_in_widget(self.stack.currentWidget(), 150, 0, 0.0)
        self.error_label.hide()
        self.finish_layout()

    def _validate(self):
        self.error_label.hide()
        name = self.name_edit.text().strip()
        if not name:
            self.name_edit.setFocus()
            self._show_error("请输入昵称")
            return
        if self.action == "host":
            if not (1024 <= int(self.port_spin.value()) <= 65535):
                self._show_error("端口范围应为 1024–65535")
                return
        else:
            try:
                host, port = parse_address(self.address_edit.text(), DEFAULT_PORT)
            except NetworkError as exc:
                self._show_error(str(exc))
                return
            self._join_host = host
            self._join_port = port
        self.accept()

    def _show_error(self, message: str):
        self.error_label.setText(message)
        self.error_label.show()
        self.finish_layout()

    @property
    def name(self) -> str:
        return self.name_edit.text().strip() or "棋手"

    @property
    def port(self) -> int:
        return int(self.port_spin.value()) if self.action == "host" else self._join_port

    @property
    def host(self) -> str:
        return self._join_host

    @property
    def host_side(self) -> Optional[int]:
        value = self.color_combo.currentData()
        if value == "red":
            return RED
        if value == "black":
            return BLACK
        return None

    @property
    def address(self) -> str:
        if self.action == "host":
            return ""
        return f"{self._join_host}:{self._join_port}"


class RoomWaitDialog(BaseDialog):
    """等待对手加入 / 等待服务器开始。"""

    def __init__(self, title: str, address: str, status: str, parent=None):
        super().__init__(title, "局域网真人对战", parent, width=540)
        self._address = address
        self.status_label = QLabel(status, self.card)
        self.status_label.setObjectName("H1")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setWordWrap(True)
        self.content_layout.addWidget(self.status_label)

        self.detail_label = QLabel(
            "把下面的地址告诉好友，让他在「连接服务器」中输入。" if address else "正在连接对方，请稍候…",
            self.card,
        )
        self.detail_label.setObjectName("Sub")
        self.detail_label.setAlignment(Qt.AlignCenter)
        self.detail_label.setWordWrap(True)
        self.content_layout.addWidget(self.detail_label)

        self.address_row = QWidget(self.card)
        row = QHBoxLayout(self.address_row)
        row.setContentsMargins(0, 4, 0, 0)
        self.address_edit = QLineEdit(self.address_row)
        self.address_edit.setReadOnly(True)
        self.address_edit.setObjectName("RoomAddress")
        self.address_edit.setText(address)
        self.address_edit.setMinimumHeight(36)
        row.addWidget(self.address_edit, 1)
        self.copy_btn = QPushButton("复制", self.address_row)
        self.copy_btn.setObjectName("Secondary")
        self.copy_btn.setCursor(Qt.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy)
        row.addWidget(self.copy_btn)
        self.content_layout.addWidget(self.address_row)
        self.address_row.setVisible(bool(address))

        self.error_label = QLabel("", self.card)
        self.error_label.setStyleSheet(f"color: {THEME_RED};")
        self.error_label.setWordWrap(True)
        self.error_label.setAlignment(Qt.AlignCenter)
        self.error_label.hide()
        self.content_layout.addWidget(self.error_label)

        self.cancel_btn = self.add_footer_button("取消", "Secondary", self.reject, 78)
        self.finish_layout()

    def _copy(self):
        QApplication.clipboard().setText(self._address)
        self.copy_btn.setText("已复制")
        self.copy_btn.setEnabled(False)

    def set_address(self, address: str):
        self._address = address
        self.address_edit.setText(address)
        self.address_row.setVisible(bool(address))

    def set_status(self, status: str):
        self.status_label.setText(status)

    def mark_ready(self, status: str = "对手已加入，正在开始…"):
        self.status_label.setText(status)
        self.detail_label.setText("即将进入对局。")
        self.cancel_btn.setEnabled(False)

    def set_error(self, message: str):
        self.status_label.setText("连接失败")
        self.detail_label.setText("请检查地址、端口和防火墙设置。")
        self.error_label.setText(message)
        self.error_label.show()
        self.cancel_btn.setText("关闭")
        self.finish_layout()


class SettingsDialog(BaseDialog):
    def __init__(self, config: Config, profile: Profile, parent=None):
        super().__init__("设置", "偏好会保存在 config/config.json", parent, width=560)
        self.config = config
        self.profile = profile

        summary = QLabel(
            f"当前评分 <b>{profile.rating}</b>　·　已对弈 <b>{profile.games}</b> 局　·　"
            f"近期准确率 <b>{profile.accuracy:.1f}%</b>" if profile.accuracy is not None
            else f"当前评分 <b>{profile.rating}</b>　·　已对弈 <b>{profile.games}</b> 局",
            self.card,
        )
        summary.setObjectName("Sub")
        self.content_layout.addWidget(summary)
        model_label = QLabel(profile.ml_summary(), self.card)
        model_label.setObjectName("Muted")
        model_label.setWordWrap(True)
        self.content_layout.addWidget(model_label)

        name_row = QWidget(self.card)
        name_layout = QHBoxLayout(name_row)
        name_layout.setContentsMargins(0, 0, 0, 0)
        name_label = QLabel("玩家昵称", name_row)
        name_label.setObjectName("CardTitle")
        name_layout.addWidget(name_label)
        name_layout.addStretch(1)
        self.name_edit = QLineEdit(name_row)
        self.name_edit.setMaxLength(20)
        self.name_edit.setFixedWidth(220)
        self.name_edit.setText(str(config.get("player_name", "棋手")))
        name_layout.addWidget(self.name_edit)
        self.content_layout.addWidget(name_row)

        self.sound_switch = self._add_toggle(
            "音效", "落子、吃子与将军提示音"
        )
        self.sound_switch.setChecked(bool(config.get("sound", True)))
        self.hints_switch = self._add_toggle(
            "落子提示", "选中棋子时显示所有合法落点"
        )
        self.hints_switch.setChecked(bool(config.get("show_hints", True)))
        self.last_move_switch = self._add_toggle(
            "标记上一步", "在棋盘上高亮双方最近一步"
        )
        self.last_move_switch.setChecked(bool(config.get("show_last_move", True)))
        self.animations_switch = self._add_toggle(
            "界面动画", "棋子移动轨迹、面板和对话框过渡效果"
        )
        self.animations_switch.setChecked(bool(config.get("animations", True)))
        self.autosave_switch = self._add_toggle(
            "自动保存棋谱", "对局结束后自动写入本地 records 目录"
        )
        self.autosave_switch.setChecked(bool(config.get("auto_save", True)))

        limit_row = QWidget(self.card)
        limit_layout = QHBoxLayout(limit_row)
        limit_layout.setContentsMargins(0, 0, 0, 0)
        limit_text = QVBoxLayout()
        limit_text.setSpacing(1)
        limit_title = QLabel("最多保留棋谱", limit_row)
        limit_title.setFont(ui_font(10, QFont.DemiBold))
        limit_sub = QLabel("超出后自动删除最早的对局记录", limit_row)
        limit_sub.setObjectName("Sub")
        limit_text.addWidget(limit_title)
        limit_text.addWidget(limit_sub)
        limit_layout.addLayout(limit_text, 1)
        self.limit_spin = QSpinBox(limit_row)
        self.limit_spin.setRange(50, 2000)
        self.limit_spin.setSingleStep(50)
        self.limit_spin.setValue(int(config.get("records_limit", 300)))
        self.limit_spin.setFixedWidth(100)
        limit_layout.addWidget(self.limit_spin)
        self.content_layout.addWidget(limit_row)

        self.add_footer_button("取消", "Secondary", self.reject, 78)
        self.add_footer_button("保存设置", "Primary", self._save, 100)
        self.finish_layout()

    def _add_toggle(self, title: str, subtitle: str) -> ToggleSwitch:
        row = QWidget(self.card)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 2, 0, 2)
        text = QVBoxLayout()
        text.setSpacing(1)
        title_label = QLabel(title, row)
        title_label.setFont(ui_font(10, QFont.DemiBold))
        sub_label = QLabel(subtitle, row)
        sub_label.setObjectName("Sub")
        text.addWidget(title_label)
        text.addWidget(sub_label)
        layout.addLayout(text, 1)
        switch = ToggleSwitch(row)
        layout.addWidget(switch)
        self.content_layout.addWidget(row)
        return switch

    def _save(self):
        name = self.name_edit.text().strip() or "棋手"
        self.config.set("player_name", name)
        self.config.set("sound", self.sound_switch.isChecked())
        self.config.set("show_hints", self.hints_switch.isChecked())
        self.config.set("show_last_move", self.last_move_switch.isChecked())
        self.config.set("animations", self.animations_switch.isChecked())
        self.config.set("auto_save", self.autosave_switch.isChecked())
        self.config.set("records_limit", int(self.limit_spin.value()))
        self.profile.data["player_name"] = name
        self.profile.save()
        self.config.save()
        self.accept()


class HistoryDialog(BaseDialog):
    def __init__(self, store: HistoryStore, profile: Profile, parent=None):
        super().__init__("棋谱记录", "所有对局保存在本地 records 目录", parent, width=880)
        self.store = store
        self.profile = profile
        self.records: List[Dict[str, Any]] = []
        self.chosen_record: Optional[Dict[str, Any]] = None

        self.summary = QLabel("", self.card)
        self.summary.setObjectName("Sub")
        self.content_layout.addWidget(self.summary)

        self.table = QTableWidget(0, 6, self.card)
        self.table.setHorizontalHeaderLabels(["时间", "对手", "结果", "回合", "评分", "用时"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setFixedHeight(350)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.table.doubleClicked.connect(self._replay)
        self.content_layout.addWidget(self.table)

        self.empty_label = QLabel("暂无对局记录。完成一局后，棋谱会自动出现在这里。", self.card)
        self.empty_label.setObjectName("Sub")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.hide()
        self.content_layout.addWidget(self.empty_label)

        self.replay_btn = self.add_footer_button("复盘", "Primary", self._replay, 88)
        self.delete_btn = self.add_footer_button("删除", "Danger", self._delete, 78)
        self.clear_btn = self.add_footer_button("清空记录", "Ghost", self._clear, 88)
        self.add_footer_button("关闭", "Secondary", self.reject, 78)
        self._load()
        self.finish_layout()

    def _load(self):
        self.records = self.store.list_records(500)
        self.table.setRowCount(0)
        for record in self.records:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setRowHeight(row, 34)
            result = record.get("result") or {}
            winner = result.get("winner")
            player_side = record.get("player_side", "red")
            reason = result.get("reason", "")
            if winner is None:
                text = "未完成" if reason == "abandoned" else "中断" if reason == "disconnect" else "和棋"
                color = QColor(MUTED)
            elif winner == player_side:
                text = "胜利"
                color = QColor(GREEN)
            else:
                text = "惜败"
                color = QColor(THEME_RED)
            if record.get("mode") == "human":
                opponent = str(record.get("ai_name") or "对手")
                opponent_text = f"{opponent} · 真人"
            else:
                opponent_text = f"{record.get('ai_name', '电脑')} · Lv.{record.get('ai_level', '?')}"
            values = [
                self._format_date(record.get("ended_at", "")),
                opponent_text,
                text,
                str(len(record.get("moves") or [])),
                self._format_delta(record.get("rating_delta")),
                self._format_duration(record.get("duration_seconds", 0)),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 2:
                    item.setForeground(color)
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                elif col == 4 and record.get("rating_delta") is not None:
                    delta = int(record["rating_delta"])
                    item.setForeground(QColor(GREEN if delta > 0 else THEME_RED if delta < 0 else MUTED))
                elif col in (0, 3, 5):
                    item.setForeground(QColor(SUBTEXT))
                item.setTextAlignment(
                    Qt.AlignVCenter | (Qt.AlignLeft if col == 1 else Qt.AlignCenter)
                )
                self.table.setItem(row, col, item)
        self.empty_label.setVisible(not self.records)
        self.table.setVisible(bool(self.records))
        for button in (self.replay_btn, self.delete_btn):
            button.setEnabled(bool(self.records))
        self.clear_btn.setEnabled(bool(self.records))
        wins = int(self.profile.data.get("wins", 0))
        draws = int(self.profile.data.get("draws", 0))
        losses = int(self.profile.data.get("losses", 0))
        accuracy = self.profile.accuracy
        accuracy_text = f"{accuracy:.1f}%" if accuracy is not None else "—"
        self.summary.setText(
            f"评分 <b>{self.profile.rating}</b>　·　{wins} 胜 {draws} 和 {losses} 负　·　"
            f"近期准确率 <b>{accuracy_text}</b>　·　本地共 <b>{len(self.records)}</b> 份棋谱"
        )

    @staticmethod
    def _format_date(raw: str) -> str:
        try:
            return datetime.fromisoformat(raw).strftime("%m-%d %H:%M")
        except Exception:
            return raw[:16] or "—"

    @staticmethod
    def _format_delta(value) -> str:
        if value is None:
            return "—"
        try:
            delta = int(value)
        except Exception:
            return "—"
        return f"+{delta}" if delta > 0 else str(delta)

    @staticmethod
    def _format_duration(seconds) -> str:
        try:
            seconds = max(0, int(seconds))
        except Exception:
            return "—"
        return f"{seconds // 60:02d}:{seconds % 60:02d}"

    def _selected_record(self) -> Optional[Dict[str, Any]]:
        row = self.table.currentRow()
        if 0 <= row < len(self.records):
            return self.records[row]
        return None

    def _replay(self, *args):
        record = self._selected_record()
        if record is None:
            return
        self.chosen_record = record
        self.accept()

    def _delete(self):
        record = self._selected_record()
        if record is None:
            return
        if not MessageDialog.confirm(
            self, "删除棋谱", "确定删除这份对局记录吗？",
            detail=record.get("result", {}).get("text", ""), confirm_text="删除", danger=True,
        ):
            return
        self.store.delete_record(record.get("id", ""))
        self._load()

    def _clear(self):
        if not self.records:
            return
        if not MessageDialog.confirm(
            self, "清空棋谱", f"将永久删除本地 {len(self.records)} 份对局记录，此操作无法撤销。",
            confirm_text="全部清空", danger=True,
        ):
            return
        self.store.clear_records()
        self._load()


class GameOverDialog(BaseDialog):
    def __init__(self, record: Dict[str, Any], player_side: int,
                 next_auto_level: Optional[int] = None, parent=None):
        super().__init__("对局结束", "", parent, width=560)
        self.action = "close"
        self.human = record.get("mode") == "human"
        result = record.get("result") or {}
        winner = result.get("winner")
        reason = result.get("reason", "")
        if winner is None:
            if reason == "disconnect":
                title, color, subtitle = "对局中断", QColor(SUBTEXT), "对方已离开，本局结束"
            elif reason == "abandoned":
                title, color, subtitle = "未完成", QColor(SUBTEXT), result.get("text", "未完成")
            else:
                title, color, subtitle = "和棋", QColor(SUBTEXT), result.get("text", "和棋")
        elif winner == ("red" if player_side == RED else "black"):
            title, color, subtitle = "胜利", QColor(GREEN), result.get("text", "红方胜")
        else:
            title, color, subtitle = "惜败", QColor(THEME_RED), result.get("text", "黑方胜")

        hero = QLabel(title, self.card)
        hero.setAlignment(Qt.AlignCenter)
        hero.setStyleSheet(f"color: {color.name()}; font-size: 30pt; font-weight: 700;")
        self.content_layout.addWidget(hero)
        reason = QLabel(subtitle, self.card)
        reason.setObjectName("Sub")
        reason.setAlignment(Qt.AlignCenter)
        self.content_layout.addWidget(reason)

        grid = QGridLayout()
        grid.setSpacing(9)
        delta = record.get("rating_delta")
        delta_text = "—"
        if delta is not None:
            delta = int(delta)
            delta_text = f"+{delta}" if delta > 0 else str(delta)
        accuracy = record.get("accuracy")
        acpl = record.get("acpl")
        moves = len(record.get("moves") or [])
        stats = [
            ("评分变化", delta_text),
            ("准确率", f"{accuracy:.1f}%" if accuracy is not None else "—"),
            ("平均损失", f"{acpl:.1f}" if acpl is not None else "—"),
            ("总手数", f"{moves} 手"),
        ]
        for index, (label, value) in enumerate(stats):
            box = QFrame(self.card)
            box.setObjectName("PlayerCard")
            box_layout = QVBoxLayout(box)
            box_layout.setContentsMargins(12, 8, 12, 8)
            box_layout.setSpacing(2)
            value_label = QLabel(value, box)
            value_label.setObjectName("H2")
            value_label.setAlignment(Qt.AlignCenter)
            if label == "评分变化" and delta is not None:
                value_label.setStyleSheet(
                    f"color: {GREEN if int(delta) > 0 else THEME_RED if int(delta) < 0 else SUBTEXT};"
                    "font-size: 15pt; font-weight: 700;"
                )
            name_label = QLabel(label, box)
            name_label.setObjectName("Sub")
            name_label.setAlignment(Qt.AlignCenter)
            box_layout.addWidget(value_label)
            box_layout.addWidget(name_label)
            grid.addWidget(box, index // 2, index % 2)
        self.content_layout.addLayout(grid)

        auto_mode = bool(record.get("auto_mode"))
        rating_after = record.get("rating_after")
        if self.human:
            opponent = record.get("ai_name", "对手")
            note = f"真人对战 · 对手 {opponent} · 本局不计入人机评分"
        elif auto_mode and next_auto_level and rating_after is not None:
            note = (
                f"自动强度：下一局 Lv.{next_auto_level} "
                f"{difficulty(next_auto_level).name} · 当前评分 {rating_after}"
            )
        elif auto_mode:
            note = "自动强度将在下一局根据最新评分调整"
        else:
            level = int(record.get("ai_level", 3) or 3)
            note = f"固定强度 · Lv.{level} {difficulty(level).name}"
        note_label = QLabel(note, self.card)
        note_label.setObjectName("Sub")
        note_label.setAlignment(Qt.AlignCenter)
        self.content_layout.addWidget(note_label)

        self.add_footer_button("关闭", "Ghost", self._close, 72)
        self.add_footer_button("查看棋谱", "Secondary", self._history, 92)
        if not self.human:
            self.add_footer_button("再来一局", "Primary", self._again, 100)
        self.finish_layout()

    def _close(self):
        self.action = "close"
        self.reject()

    def _history(self):
        self.action = "history"
        self.accept()

    def _again(self):
        self.action = "again"
        self.accept()
