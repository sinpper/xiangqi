"""主窗口与对局流程。"""
from __future__ import annotations

import random
import time
from datetime import datetime
from typing import Dict, Optional, Set

from PyQt5.QtCore import QEvent, QPoint, QRect, QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QIcon, QKeySequence
from PyQt5.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDialog, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QLabel, QLayout, QPushButton, QScrollArea, QShortcut,
    QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..ai import DIFFICULTIES, difficulty
from ..config import Config
from ..constants import BLACK, RED, move_from_uci, uci_from_move
from ..game import Game, GameResult
from ..history import HistoryStore, Profile
from ..learning import choose_opening
from ..network import NetworkSession
from ..notation import move_to_chinese
from ..performance import analyze_moves
from ..search import SearchLimits, SearchResult, XiangqiEngine
from .dialogs import (
    GameOverDialog, HistoryDialog, MessageDialog, NewGameDialog, OnlineSetupDialog,
    RoomWaitDialog, SettingsDialog, StartModeDialog,
)
from .sound import SoundPlayer
from .theme import app_icon, make_shadow
from .widgets import BoardWidget, PlayerRow, ResizeHandle, Toast, TitleBar, fade_in_widget


class AIWorker(QThread):
    result_ready = pyqtSignal(object, int, str)

    def __init__(
        self,
        board,
        limits: SearchLimits,
        token: int,
        mode: str,
        parent=None,
        engine: Optional[XiangqiEngine] = None,
    ):
        super().__init__(parent)
        self.board = board
        self.limits = limits
        self.token = token
        self.mode = mode
        self.engine: XiangqiEngine = engine or XiangqiEngine()
        self._cancelled = False

    def cancel(self):
        self._cancelled = True
        engine = self.engine
        if engine is not None:
            engine.cancel()

    def run(self):
        try:
            engine = self.engine
            if self._cancelled:
                return
            result = engine.search(self.board, self.limits)
            if not self._cancelled:
                self.result_ready.emit(result, self.token, self.mode)
        except Exception as exc:  # 搜索失败时让主线程兜底
            if not self._cancelled:
                self.result_ready.emit(None, self.token, f"{self.mode}|error:{exc}")


class AnalysisWorker(QThread):
    analysis_ready = pyqtSignal(object, int)

    def __init__(self, initial_fen: str, moves, player_side: int, token: int, parent=None):
        super().__init__(parent)
        self.initial_fen = initial_fen
        self.moves = moves
        self.player_side = player_side
        self.token = token
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            result = analyze_moves(
                self.initial_fen, self.moves, self.player_side, budget_ms=1500
            )
        except Exception:
            result = None
        if not self._cancelled:
            self.analysis_ready.emit(result, self.token)


def _safe_level(level) -> int:
    try:
        return max(1, min(6, int(level)))
    except Exception:
        return 3


def _fmt_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("中国象棋 · 人机与联机对弈")
        self.setWindowIcon(app_icon())
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMinimumSize(1000, 680)

        self.config = Config()
        limit = int(self.config.get("records_limit", 300))
        self.history = HistoryStore(limit=limit)
        self.profile: Profile = self.history.profile
        self.sound = SoundPlayer(bool(self.config.get("sound", True)))
        # 复用置换表/历史启发，跨手保留搜索积累，提升中后盘棋力。
        self._engine = XiangqiEngine()

        self.game: Optional[Game] = None
        self.session: Optional[NetworkSession] = None
        self._online_dialog: Optional[RoomWaitDialog] = None
        self._host_side_choice: Optional[int] = None
        self._online_starting = False
        self._mode_selector_open = False
        self.review_mode = False
        self._review_record: Optional[Dict] = None
        self._review_duration = 0
        self._review_full_game: Optional[Game] = None
        self._review_player_side = RED
        self._review_initial_fen: Optional[str] = None
        self._review_index = 0
        self._review_total = 0
        self._busy = False
        self._busy_text = ""
        self._pending_move_uci: Optional[str] = None
        self._pending_token = 0
        self._analysis_active = False
        self._analysis = None
        self._finish_started = False
        self._result_dialog_shown = False
        self._rating_applied = False
        self._persisted_record: Optional[Dict] = None
        self._record_saved = False
        self._closing = False
        self._loading = True
        self._game_seq = 0
        self._ai_token = 0
        self._analysis_token = 0
        self._opening_key = ""
        self._worker: Optional[AIWorker] = None
        self._analysis_worker: Optional[AnalysisWorker] = None
        self._workers: Set[QThread] = set()
        self._handles = []
        self._shortcuts = []
        self._pre_fullscreen_max = False

        self._clock = QTimer(self)
        self._clock.setInterval(1000)
        self._clock.timeout.connect(self._clock_tick)

        self._build_ui()
        self._restore_geometry()
        self._bind_shortcuts()
        self.toast = Toast(self)
        self._loading = False
        self._show_idle()
        QTimer.singleShot(220, self._choose_start_mode)

    # ------------------------------------------------------------------
    # 界面
    # ------------------------------------------------------------------
    def _build_ui(self):
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(12, 12, 12, 12)
        self._outer.setSpacing(0)

        self.root = QFrame(self)
        self.root.setObjectName("Root")
        self._outer.addWidget(self.root)
        self._root_shadow = make_shadow(self.root, 38, 9, 80)

        root_layout = QVBoxLayout(self.root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.titlebar = TitleBar(self.root)
        self.titlebar.set_icon(app_icon().pixmap(24, 24))
        self.titlebar.set_title("中国象棋", "人机 · 联机 · 本地棋谱")
        self.titlebar.minimize_clicked.connect(self.showMinimized)
        self.titlebar.maximize_clicked.connect(self._toggle_maximize)
        self.titlebar.close_clicked.connect(self.close)
        root_layout.addWidget(self.titlebar)

        body = QHBoxLayout()
        body.setContentsMargins(18, 0, 18, 18)
        body.setSpacing(16)
        root_layout.addLayout(body, 1)

        board_card = QFrame(self.root)
        board_card.setObjectName("Card")
        self.board_card = board_card
        board_layout = QVBoxLayout(board_card)
        board_layout.setContentsMargins(8, 8, 8, 8)
        self.board = BoardWidget(board_card)
        self.board.set_animations_enabled(bool(self.config.get("animations", True)))
        self.board.move_requested.connect(self._on_player_move)
        board_layout.addWidget(self.board)
        body.addWidget(board_card, 1)

        self.right_scroll = QScrollArea(self.root)
        self.right_scroll.setFrameShape(QFrame.NoFrame)
        self.right_scroll.setWidgetResizable(True)
        self.right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.right_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.right_scroll.setFixedWidth(374)
        self.right_scroll.setStyleSheet("QScrollArea { background: transparent; }")
        body.addWidget(self.right_scroll, 0)

        right_content = QWidget(self.right_scroll)
        right_content.setMinimumWidth(330)
        right_layout = QVBoxLayout(right_content)
        right_layout.setContentsMargins(0, 0, 2, 0)
        right_layout.setSpacing(12)
        right_layout.setSizeConstraint(QLayout.SetMinimumSize)
        self.right_scroll.setWidget(right_content)

        # ---- 对局状态 ----
        status_card = QFrame(right_content)
        status_card.setObjectName("Card")
        status_layout = QVBoxLayout(status_card)
        status_layout.setContentsMargins(15, 11, 15, 11)
        status_layout.setSpacing(4)

        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.status_label = QLabel("准备开始", status_card)
        self.status_label.setObjectName("Status")
        status_row.addWidget(self.status_label, 1)
        from .widgets import BusySpinner

        self.spinner = BusySpinner(status_card)
        status_row.addWidget(self.spinner, 0, Qt.AlignVCenter)
        self.mode_badge = QLabel("人机对战", status_card)
        self.mode_badge.setObjectName("Badge")
        self.mode_badge.setAlignment(Qt.AlignCenter)
        status_row.addWidget(self.mode_badge, 0, Qt.AlignVCenter)
        status_layout.addLayout(status_row)

        info_row = QHBoxLayout()
        self.turn_label = QLabel("第 1 回合 · 红方行棋", status_card)
        self.turn_label.setObjectName("Sub")
        info_row.addWidget(self.turn_label, 1)
        self.clock_label = QLabel("00:00", status_card)
        self.clock_label.setObjectName("Sub")
        info_row.addWidget(self.clock_label, 0, Qt.AlignRight)
        status_layout.addLayout(info_row)

        self.detail_label = QLabel("点击棋子，开始对局", status_card)
        self.detail_label.setObjectName("Muted")
        status_layout.addWidget(self.detail_label)
        right_layout.addWidget(status_card)

        # ---- 玩家 ----
        players_card = QFrame(right_content)
        players_card.setObjectName("Card")
        players_layout = QVBoxLayout(players_card)
        players_layout.setContentsMargins(9, 9, 9, 9)
        players_layout.setSpacing(5)
        self.ai_row = PlayerRow("电脑", "Lv.3 中级", BLACK, players_card)
        self.player_row = PlayerRow("棋手", "你 · 执红", RED, players_card)
        players_layout.addWidget(self.ai_row)
        divider = QFrame(players_card)
        divider.setObjectName("Divider")
        divider.setFixedHeight(1)
        players_layout.addWidget(divider)
        players_layout.addWidget(self.player_row)
        right_layout.addWidget(players_card)

        # ---- 控制 ----
        control_card = QFrame(right_content)
        control_card.setObjectName("Card")
        control_layout = QVBoxLayout(control_card)
        control_layout.setContentsMargins(14, 11, 14, 11)
        control_layout.setSpacing(7)

        control_head = QHBoxLayout()
        control_head.setSpacing(6)
        self.level_title = QLabel("电脑强度", control_card)
        self.level_title.setObjectName("CardTitle")
        control_head.addWidget(self.level_title)
        control_head.addStretch(1)
        control_layout.addLayout(control_head)

        self.level_combo = QComboBox(control_card)
        self.level_combo.addItem("自动 · 按近期表现匹配", 0)
        for level in sorted(DIFFICULTIES):
            item = DIFFICULTIES[level]
            self.level_combo.addItem(f"{item.level}  {item.name}", item.level)
        self.level_combo.setToolTip("自动会按近期表现动态调整；也可固定强度")
        self.level_combo.currentIndexChanged.connect(self._on_level_selected)
        control_layout.addWidget(self.level_combo)

        self.auto_hint = QLabel("自动强度会根据近期表现调整", control_card)
        self.auto_hint.setObjectName("Muted")
        control_layout.addWidget(self.auto_hint)

        self.new_btn = QPushButton("新对局", control_card)
        self.new_btn.setObjectName("Primary")
        self.new_btn.setCursor(Qt.PointingHandCursor)
        self.new_btn.setToolTip("新建一局（Ctrl+N）")
        self.new_btn.clicked.connect(self._on_new_game)
        control_layout.addWidget(self.new_btn)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.undo_btn = QPushButton("悔棋", control_card)
        self.undo_btn.setObjectName("Secondary")
        self.undo_btn.setToolTip("退回上一手（Ctrl+Z）")
        self.undo_btn.clicked.connect(self._on_undo)
        self.hint_btn = QPushButton("提示", control_card)
        self.hint_btn.setObjectName("Secondary")
        self.hint_btn.setToolTip("让电脑提示一步（Ctrl+H）")
        self.hint_btn.clicked.connect(self._on_hint)
        self.resign_btn = QPushButton("认输", control_card)
        self.resign_btn.setObjectName("Danger")
        self.resign_btn.clicked.connect(self._on_resign)
        for button in (self.undo_btn, self.hint_btn, self.resign_btn):
            actions.addWidget(button, 1)
        control_layout.addLayout(actions)

        links = QHBoxLayout()
        links.setSpacing(2)
        self.settings_btn = QPushButton("设置", control_card)
        self.settings_btn.setObjectName("Ghost")
        self.settings_btn.clicked.connect(self._open_settings)
        self.history_btn = QPushButton("棋谱", control_card)
        self.history_btn.setObjectName("Ghost")
        self.history_btn.clicked.connect(self._open_history)
        self.full_btn = QPushButton("全屏", control_card)
        self.full_btn.setObjectName("Ghost")
        self.full_btn.clicked.connect(self._toggle_fullscreen)
        for button in (self.settings_btn, self.history_btn, self.full_btn):
            links.addWidget(button, 1)
        control_layout.addLayout(links)
        right_layout.addWidget(control_card)

        # ---- 棋谱 ----
        moves_card = QFrame(right_content)
        moves_card.setObjectName("Card")
        moves_layout = QVBoxLayout(moves_card)
        moves_layout.setContentsMargins(12, 9, 12, 9)
        moves_layout.setSpacing(5)
        moves_head = QHBoxLayout()
        moves_title = QLabel("棋谱", moves_card)
        moves_title.setObjectName("CardTitle")
        moves_head.addWidget(moves_title)
        moves_head.addStretch(1)
        self.move_count_label = QLabel("0 手", moves_card)
        self.move_count_label.setObjectName("Badge")
        self.move_count_label.setAlignment(Qt.AlignCenter)
        moves_head.addWidget(self.move_count_label)
        moves_layout.addLayout(moves_head)

        self.review_bar = QFrame(moves_card)
        self.review_bar.setObjectName("ReviewBar")
        review_layout = QHBoxLayout(self.review_bar)
        review_layout.setContentsMargins(0, 0, 0, 0)
        review_layout.setSpacing(6)
        self.review_label = QLabel("第 0 / 0 手", self.review_bar)
        self.review_label.setObjectName("Sub")
        review_layout.addWidget(self.review_label)
        review_layout.addStretch(1)
        self.review_prev_btn = QPushButton("←", self.review_bar)
        self.review_prev_btn.setObjectName("Arrow")
        self.review_prev_btn.setFixedSize(36, 28)
        self.review_prev_btn.setFont(QFont("Segoe UI", 13))
        self.review_prev_btn.setToolTip("上一步（←）")
        self.review_prev_btn.clicked.connect(self._review_prev)
        review_layout.addWidget(self.review_prev_btn)
        self.review_next_btn = QPushButton("→", self.review_bar)
        self.review_next_btn.setObjectName("Arrow")
        self.review_next_btn.setFixedSize(36, 28)
        self.review_next_btn.setFont(QFont("Segoe UI", 13))
        self.review_next_btn.setToolTip("下一步（→）")
        self.review_next_btn.clicked.connect(self._review_next)
        review_layout.addWidget(self.review_next_btn)
        self.review_bar.hide()
        moves_layout.addWidget(self.review_bar)

        self.move_table = QTableWidget(0, 3, moves_card)
        self.move_table.setHorizontalHeaderLabels(["回合", "红方", "黑方"])
        self.move_table.verticalHeader().setVisible(False)
        self.move_table.setShowGrid(False)
        self.move_table.setAlternatingRowColors(True)
        self.move_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.move_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.move_table.setFocusPolicy(Qt.NoFocus)
        self.move_table.setMinimumHeight(110)
        self.move_table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        header = self.move_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        self.move_table.setColumnWidth(0, 42)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setFixedHeight(24)
        self.move_table.verticalHeader().setDefaultSectionSize(24)
        moves_layout.addWidget(self.move_table, 1)
        right_layout.addWidget(moves_card, 1)

        # 窗口缩放手柄
        for edges in (
            ResizeHandle.LEFT, ResizeHandle.RIGHT, ResizeHandle.TOP, ResizeHandle.BOTTOM,
            ResizeHandle.LEFT | ResizeHandle.TOP, ResizeHandle.RIGHT | ResizeHandle.TOP,
            ResizeHandle.LEFT | ResizeHandle.BOTTOM, ResizeHandle.RIGHT | ResizeHandle.BOTTOM,
        ):
            handle = ResizeHandle(self, edges)
            handle.show()
            self._handles.append(handle)
        self._layout_handles()

    def _bind_shortcuts(self):
        bindings = [
            ("Ctrl+N", self._on_new_game),
            ("Ctrl+Z", self._on_undo),
            ("Ctrl+H", self._on_hint),
            ("F11", self._toggle_fullscreen),
        ]
        for key, callback in bindings:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(callback)
            self._shortcuts.append(shortcut)

        self._review_prev_shortcut = QShortcut(QKeySequence(Qt.Key_Left), self)
        self._review_prev_shortcut.setContext(Qt.WindowShortcut)
        self._review_prev_shortcut.activated.connect(self._review_prev)
        self._review_prev_shortcut.setEnabled(False)
        self._review_next_shortcut = QShortcut(QKeySequence(Qt.Key_Right), self)
        self._review_next_shortcut.setContext(Qt.WindowShortcut)
        self._review_next_shortcut.activated.connect(self._review_next)
        self._review_next_shortcut.setEnabled(False)

    # ------------------------------------------------------------------
    # 窗口
    # ------------------------------------------------------------------
    def _restore_geometry(self):
        window = self.config.get("window") or {}
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else QRect(0, 0, 1280, 800)
        width = max(self.minimumWidth(), min(int(window.get("width", 1280)), avail.width() - 40))
        height = max(self.minimumHeight(), min(int(window.get("height", 840)), avail.height() - 40))
        width = max(self.minimumWidth(), width)
        height = max(self.minimumHeight(), height)
        x = window.get("x")
        y = window.get("y")
        if x is None or y is None:
            x = avail.center().x() - width // 2
            y = avail.center().y() - height // 2
        else:
            rect = QRect(int(x), int(y), width, height)
            visible = any(
                s.availableGeometry().intersects(rect) for s in QApplication.screens()
            )
            if not visible:
                x = avail.center().x() - width // 2
                y = avail.center().y() - height // 2
        # 避免窗口大部分跑到屏幕外（例如更换分辨率或曾在离屏环境运行）。
        x = max(avail.left(), min(int(x), avail.left() + max(0, avail.width() - width)))
        y = max(avail.top(), min(int(y), avail.top() + max(0, avail.height() - height)))
        self.resize(width, height)
        self.move(int(x), int(y))
        if bool(window.get("maximized", False)):
            QTimer.singleShot(0, self.showMaximized)

    def _save_geometry(self):
        geo = self.normalGeometry() if (self.isMaximized() or self.isFullScreen()) else self.geometry()
        if geo.width() <= 0 or geo.height() <= 0:
            geo = self.geometry()
        self.config.set("window.width", geo.width())
        self.config.set("window.height", geo.height())
        self.config.set("window.x", geo.x())
        self.config.set("window.y", geo.y())
        self.config.set("window.maximized", bool(self.isMaximized() and not self.isFullScreen()))
        self.config.save()

    def _layout_handles(self):
        if not self._handles:
            return
        w, h = max(1, self.width()), max(1, self.height())
        t = 6
        specs = [
            (0, 0, w, t, ResizeHandle.TOP),
            (0, h - t, w, t, ResizeHandle.BOTTOM),
            (0, t, t, max(1, h - 2 * t), ResizeHandle.LEFT),
            (w - t, t, t, max(1, h - 2 * t), ResizeHandle.RIGHT),
            (0, 0, t, t, ResizeHandle.LEFT | ResizeHandle.TOP),
            (w - t, 0, t, t, ResizeHandle.RIGHT | ResizeHandle.TOP),
            (0, h - t, t, t, ResizeHandle.LEFT | ResizeHandle.BOTTOM),
            (w - t, h - t, t, t, ResizeHandle.RIGHT | ResizeHandle.BOTTOM),
        ]
        visible = not (self.isMaximized() or self.isFullScreen())
        for handle, (x, y, ww, hh, _edges) in zip(self._handles, specs):
            handle.setGeometry(x, y, max(1, ww), max(1, hh))
            handle.setVisible(visible)
            if visible:
                handle.raise_()

    def _sync_window_state(self):
        maxed = self.isMaximized() or self.isFullScreen()
        margins = 0 if maxed else 12
        self._outer.setContentsMargins(margins, margins, margins, margins)
        self.root.setProperty("maximized", "true" if maxed else "false")
        self.root.style().unpolish(self.root)
        self.root.style().polish(self.root)
        self._root_shadow.setEnabled(not maxed)
        self.titlebar.set_maximized(self.isMaximized())
        self._layout_handles()

    def _toggle_maximize(self):
        if self.isFullScreen():
            self.showNormal()
        elif self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
        QTimer.singleShot(50, self._sync_window_state)

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            if self._pre_fullscreen_max:
                self.showMaximized()
            else:
                self.showNormal()
        else:
            self._pre_fullscreen_max = self.isMaximized()
            self.showFullScreen()
        QTimer.singleShot(60, self._sync_window_state)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_handles()
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast.reposition()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            QTimer.singleShot(0, self._sync_window_state)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._sync_window_state)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast.reposition()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if self.isFullScreen():
                self._toggle_fullscreen()
                return
            if self.board.selected is not None:
                self.board.clear_selection()
                return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------
    # 模式选择与对局启动
    # ------------------------------------------------------------------
    def _reset_review_ui(self):
        self.review_mode = False
        self._review_record = None
        self._review_full_game = None
        self._review_duration = 0
        self._review_index = 0
        self._review_total = 0
        self._review_initial_fen = None
        if hasattr(self, "review_bar"):
            self.review_bar.hide()
        if hasattr(self, "_review_prev_shortcut"):
            self._review_prev_shortcut.setEnabled(False)
            self._review_next_shortcut.setEnabled(False)

    def _show_idle(self):
        self._reset_review_ui()
        self.game = None
        self.review_mode = False
        self._busy = False
        self._busy_text = ""
        self._pending_move_uci = None
        self._pending_token += 1
        self._analysis_active = False
        self._analysis = None
        self._finish_started = False
        self._result_dialog_shown = False
        self._rating_applied = False
        self._persisted_record = None
        self._record_saved = False
        self.board.set_game(None)
        self.board.set_interactive(False)
        self.board.clear_hint()
        self.status_label.setText("请选择对战模式")
        self.turn_label.setText("人机对战 · 真人对战")
        self.detail_label.setText("点击右侧「新对局」随时开始")
        self.clock_label.setText("00:00")
        self._set_alert(False)
        self._set_mode_badge("准备开始", "Badge")
        self.ai_row.set_name("电脑 / 对手")
        self.ai_row.set_subtitle("等待开局")
        self.ai_row.set_active(False)
        self.ai_row.set_badge("")
        self.player_row.set_name(str(self.config.get("player_name", "棋手")))
        self.player_row.set_subtitle(f"你的评分 {self.profile.rating}")
        self.player_row.set_active(False)
        self.player_row.set_badge("")
        self.move_table.setRowCount(0)
        self.move_count_label.setText("0 手")
        self.level_combo.blockSignals(True)
        self.level_combo.setCurrentIndex(0)
        self.level_combo.blockSignals(False)
        self.level_combo.setEnabled(False)
        self.level_combo.show()
        self.auto_hint.show()
        self.level_title.setText("电脑强度")
        self.auto_hint.setText("选择「人机对战」后可设置电脑强度")
        self.undo_btn.setEnabled(False)
        self.hint_btn.setEnabled(False)
        self.resign_btn.setEnabled(False)
        self.new_btn.setText("新对局")
        self._update_spinner()
        self._clock.stop()
        self._fade_in_content()

    def _choose_start_mode(self):
        if self._closing or self.game is not None or self._mode_selector_open:
            return
        self._mode_selector_open = True
        try:
            dialog = StartModeDialog(self)
            accepted = dialog.exec_() == QDialog.Accepted
        finally:
            self._mode_selector_open = False
        if not accepted:
            if self.game is None:
                self._closing = True
                self.close()
                QApplication.quit()
            return
        if dialog.mode == "human":
            self._open_online_setup()
        else:
            self._start_new_game(show_dialog=True)

    def _on_new_game(self):
        if self.game is None:
            self._choose_start_mode()
            return
        if self.review_mode:
            self._start_new_game(show_dialog=True)
            return
        if self.game.mode == "human":
            if self.game.moves and not self.game.is_over:
                if not MessageDialog.confirm(
                    self,
                    "退出房间",
                    "当前联机对局尚未结束，退出会保存为「未完成」棋谱，是否继续？",
                    confirm_text="退出房间",
                ):
                    return
                self._archive_abandoned()
            elif self.game.is_over and not self._rating_applied:
                self._persist_result(None)
            self._close_session()
            self._show_idle()
            QTimer.singleShot(0, self._choose_start_mode)
            return
        self._start_new_game(show_dialog=True)

    def _open_online_setup(self):
        needs_archive = False
        if (
            self.game is not None and not self.review_mode
            and self.game.moves and not self.game.is_over
        ):
            if not MessageDialog.confirm(
                self,
                "开始联机对局",
                "当前对局尚未结束，开始联机会把它保存为「未完成」棋谱。",
                confirm_text="继续",
            ):
                return
            needs_archive = True
        dialog = OnlineSetupDialog(self.config, self)
        if dialog.exec_() != QDialog.Accepted:
            return
        if needs_archive:
            self._archive_abandoned()
        elif (
            self.game is not None and self.game.is_over
            and not self._rating_applied and not self.review_mode
        ):
            self._persist_result(self._analysis)
        name = dialog.name
        self.config.set("player_name", name)
        self.config.set("online_port", dialog.port)
        self.config.save()
        self._cancel_workers(wait=False)
        self._close_session()
        self._show_idle()
        session = NetworkSession(self)
        self.session = session
        session.peer_joined.connect(self._on_peer_joined)
        session.game_started.connect(self._on_game_started)
        session.move_received.connect(self._on_network_move)
        session.move_rejected.connect(self._on_network_reject)
        session.resigned.connect(self._on_network_resign)
        session.peer_left.connect(self._on_peer_left)
        session.error.connect(self._on_network_error)
        self._host_side_choice = dialog.host_side
        self._online_starting = False
        wait = None
        try:
            if dialog.action == "host":
                wait = RoomWaitDialog(
                    "创建房间", "正在启动房间…", "正在创建房间…", self
                )
            else:
                wait = RoomWaitDialog(
                    "连接服务器", dialog.address, "正在连接服务器…", self
                )
            wait.rejected.connect(self._on_online_cancel)
            self._online_dialog = wait
            if dialog.action == "host":
                address = session.start_host(name, dialog.port)
                wait.set_address(address)
                wait.set_status("等待对手加入…")
            else:
                session.connect_to(dialog.host, dialog.port, name)
        except Exception as exc:
            if wait is not None:
                wait.close()
                wait.deleteLater()
                if self._online_dialog is wait:
                    self._online_dialog = None
            self._close_session()
            MessageDialog.confirm(
                self, "无法开始联机", "网络初始化失败。", str(exc),
                confirm_text="知道了",
            )
            return
        if self.game is None:
            wait.exec_()
        if self._online_dialog is wait:
            self._online_dialog = None
        if self.game is None:
            self._close_session()
            self._show_idle()

    def _on_online_cancel(self):
        if self.game is None:
            self._close_session()

    def _on_peer_joined(self, name: str):
        if self.session is None or not self.session.is_host:
            return
        if self.game is not None or self._online_starting:
            return
        self._online_starting = True
        if self._online_dialog is not None:
            self._online_dialog.mark_ready(f"{name} 已加入，正在开始…")
        try:
            payload = self.session.start_game(self._host_side_choice)
        except Exception as exc:
            self._online_starting = False
            if self._online_dialog is not None:
                self._online_dialog.set_error(str(exc))
            return
        self._begin_human_game(payload)
        if self._online_dialog is not None:
            self._online_dialog.accept()

    def _on_game_started(self, payload):
        if self._closing or self.game is not None:
            return
        self._begin_human_game(payload)
        if self._online_dialog is not None:
            self._online_dialog.accept()

    def _begin_human_game(self, payload: Dict):
        side = RED if payload.get("side") in (RED, "red") else BLACK
        opponent = str(payload.get("opponent") or "对手")
        self._begin_game(
            side,
            1,
            False,
            mode="human",
            opponent=opponent,
            initial_fen=payload.get("initial_fen") or None,
        )
        self.titlebar.set_title("中国象棋", "真人对战 · 局域网")
        self._notify(
            f"联机对局开始 · 你执{'红' if side == RED else '黑'} · 对手 {opponent}"
        )

    def _begin_game(
        self,
        player_side: int,
        level: int,
        auto_mode: bool,
        mode: str = "ai",
        opponent: Optional[str] = None,
        initial_fen: Optional[str] = None,
    ):
        self._reset_review_ui()
        self._cancel_workers(wait=False)
        self._engine.clear()
        self._game_seq += 1
        self._busy = False
        self._busy_text = ""
        self._pending_move_uci = None
        self._pending_token += 1
        self._analysis_active = False
        self._analysis = None
        self._opening_key = ""
        self._finish_started = False
        self._result_dialog_shown = False
        self._rating_applied = False
        self._persisted_record = None
        self._record_saved = False
        self.review_mode = False
        self._review_record = None
        self._review_duration = 0
        human = mode == "human"
        self.game = Game(
            player_side=player_side,
            ai_level=0 if human else _safe_level(level),
            auto_mode=False if human else bool(auto_mode),
            player_name=str(self.config.get("player_name", "棋手")),
            ai_name=opponent or "电脑",
            mode="human" if human else "ai",
            initial_fen=initial_fen,
        )
        self.board.set_game(self.game)
        self.board.set_animations_enabled(bool(self.config.get("animations", True)))
        self.board.set_orientation(player_side)
        self.board.set_show_hints(bool(self.config.get("show_hints", True)))
        self.board.set_show_last_move(bool(self.config.get("show_last_move", True)))
        self.board.clear_hint()
        self._refresh_all()
        self._start_clock()
        self._fade_in_content()
        if not human:
            self.titlebar.set_title("中国象棋", "人机对战 · 本地棋谱")
        self.new_btn.setText("退出房间" if human else "新对局")
        if self.game.ai_turn and not human:
            QTimer.singleShot(650, self._start_ai)
        elif not human:
            QTimer.singleShot(900, self._welcome)

    def _start_new_game(
        self,
        show_dialog: bool = True,
        side: Optional[int] = None,
        level: Optional[int] = None,
        auto: Optional[bool] = None,
    ):
        if (
            self.game is not None and self.game.mode == "human"
            and not self.review_mode
        ):
            self._on_new_game()
            return
        choice = None
        if show_dialog:
            dialog = NewGameDialog(
                self.config, self.profile.auto_level(10), self.profile.rating, self
            )
            if dialog.exec_() != QDialog.Accepted:
                return
            if dialog.mode == "human":
                QTimer.singleShot(0, self._open_online_setup)
                return
            side, level, auto = dialog.player_side, dialog.level, dialog.auto_mode
            choice = dialog.side_choice
        if side is None:
            side = self.game.player_side if self.game else RED
        if auto is None:
            auto = bool(self.config.get("auto_strength", False))
        if level is None:
            level = _safe_level(self.config.get("difficulty", 3))
        if auto:
            level = _safe_level(self.profile.auto_level(10))

        if self.game and self.game.moves and not self.game.is_over and not self.review_mode:
            if not MessageDialog.confirm(
                self,
                "开始新对局",
                "当前对局尚未结束，开始新对局会把它保存为「未完成」棋谱。",
                confirm_text="开始新对局",
            ):
                return
            self._archive_abandoned()
        elif self.game and self.game.is_over and not self._rating_applied and not self.review_mode:
            self._persist_result(self._analysis)

        self._cancel_workers(wait=False)
        self._close_session()
        if choice is None:
            choice = "red" if side == RED else "black"
        self.config.set("player_side", choice)
        self.config.set("difficulty", _safe_level(level))
        self.config.set("auto_strength", bool(auto))
        self.config.save()
        self._begin_game(side, _safe_level(level), bool(auto))
        self._notify(f"新对局开始 · 你执{'红' if side == RED else '黑'}"
                     + (f" · 自动强度 Lv.{level}" if auto else ""))

    def _welcome(self):
        if self._closing or self.game is None or self.game.moves or self.review_mode:
            return
        if self.game.mode == "human":
            return
        side = "红" if self.game.player_side == RED else "黑"
        suffix = f" · 自动强度 Lv.{self.game.ai_level}" if self.game.auto_mode else ""
        self._notify(f"人机对弈 · 你执{side}{'先手' if side == '红' else '后手'}{suffix}")

    # ------------------------------------------------------------------
    # 玩家操作
    # ------------------------------------------------------------------
    def _on_player_move(self, frm: int, to: int):
        if self.game is None or self.review_mode or self.game.is_over:
            return
        if not self.game.player_turn or self._busy or self._analysis_active:
            return
        if self.game.mode == "human":
            if self.session is None:
                self._notify("联机连接已断开")
                return
            if not self.game.board.is_legal((frm, to)):
                self._notify("这步棋不能走")
                return
            if not self.session.is_host:
                uci = uci_from_move(frm, to)
                try:
                    if not self.session.send_move(uci, self.game.player_side):
                        raise OSError("连接已断开")
                except Exception as exc:
                    self._notify(f"发送走子失败：{exc}")
                    return
                self._begin_pending_move(uci)
                self._set_busy(True, "等待房主确认…")
                self.board.set_interactive(False)
                return
        record = self.game.apply_move((frm, to), by_player=True, elapsed_ms=self.game.turn_elapsed_ms())
        if record is None:
            self._notify("这步棋不能走")
            return
        if self.game.mode == "human" and self.session is not None and self.session.is_host:
            try:
                self.session.send_move(record.uci, record.side)
            except Exception:
                self._notify("对方连接异常，走子可能未同步")
        self.board.clear_hint()
        self._play_move_sound(record)
        self._refresh_all()
        self._animate_move(record, self._after_move)

    def _animate_move(self, record, after):
        """播放最后一手的轨迹动画；动画关闭或不可见时直接继续。"""
        if self.game is None or record is None:
            after()
            return
        duration = 180
        if self.board.animate_move(record, duration=duration, on_finished=after):
            return
        after()

    def _fade_in_content(self):
        if not bool(self.config.get("animations", True)):
            return
        fade_in_widget(self.board_card, 190, 0, 0.42)
        fade_in_widget(self.right_scroll, 190, 45, 0.58)

    def _after_move(self):
        self._refresh_all()
        if self.game is None:
            return
        if self.game.is_over:
            self._finish_game()
        elif self.game.mode == "human":
            self._refresh_interactivity()
        elif self.game.ai_turn:
            self.board.set_interactive(False)
            QTimer.singleShot(300, self._start_ai)
        else:
            self._refresh_interactivity()

    def _on_undo(self):
        if self.game is None or self.review_mode:
            return
        if self.game.mode == "human":
            self._notify("联机对局不支持悔棋")
            return
        if not self.game.moves or self.game.is_over or self._analysis_active:
            return
        self.board.stop_move_animation()
        self._cancel_ai()
        self._cancel_analysis(wait=False)
        count = self.game.undo_for_player()
        if count <= 0:
            self._notify("没有可悔的棋")
            return
        self._busy = False
        self._busy_text = ""
        self._analysis_active = False
        self._analysis = None
        self._finish_started = False
        self._result_dialog_shown = False
        self._rating_applied = False
        self._persisted_record = None
        self._record_saved = False
        self.board.clear_hint()
        self.board.clear_selection()
        self._refresh_all()
        self._start_clock()
        if self.game.ai_turn:
            QTimer.singleShot(300, self._start_ai)
        self._notify(f"已倒退 {count} 手")

    def _on_hint(self):
        if self.game is None or self.review_mode or self.game.is_over:
            return
        if self.game.mode == "human":
            self._notify("联机对局不提供提示")
            return
        if not self.game.player_turn or self._busy or self._analysis_active or self._worker:
            return
        self._ai_token += 1
        token = self._ai_token
        self._set_busy(True, "正在分析提示…")
        limits = SearchLimits(max_depth=4, time_ms=550, full_root=True)
        worker = AIWorker(self.game.board.copy(), limits, token, "hint", self, self._engine)
        self._worker = worker
        self._workers.add(worker)
        worker.result_ready.connect(self._on_search_done)
        worker.finished.connect(lambda: self._workers.discard(worker))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_resign(self):
        if self.game is None or self.review_mode or self.game.is_over or self._analysis_active:
            return
        if not self.game.moves:
            self._notify("还没有走棋，无需认输")
            return
        human = self.game.mode == "human"
        if not MessageDialog.confirm(
            self, "确认认输",
            "认输后本局将立即结束。" if human else "认输后本局将立即结束，并计入棋力评分。",
            confirm_text="认输", danger=True,
        ):
            return
        self.board.stop_move_animation()
        self._cancel_ai()
        self._busy = False
        self.game.resign(self.game.player_side)
        if human and self.session is not None:
            try:
                self.session.send_resign(
                    "red" if self.game.player_side == RED else "black"
                )
            except Exception:
                pass
        self.board.clear_selection()
        self._finish_game()

    # ------------------------------------------------------------------
    # AI 搜索
    # ------------------------------------------------------------------
    def _start_ai(self):
        if self._closing or self.game is None or self.review_mode:
            return
        if self.game.mode == "human":
            return
        if self.game.is_over or not self.game.ai_turn:
            return
        if self._busy or self._worker is not None or self._analysis_active:
            return
        level = _safe_level(self.game.ai_level)
        self._ai_token += 1
        token = self._ai_token
        self._set_busy(True, "电脑思考中…")
        # 高难度开局优先使用学习到的开局偏好；只影响第一手，避免削弱中残局搜索。
        self._opening_key = ""
        if level >= 4 and len(self.game.moves) <= 1:
            history = [record.uci for record in self.game.moves]
            opening = choose_opening(
                self.profile.data,
                self.game.board.side,
                history,
                self.game.board,
                level,
            )
            if opening is not None:
                move, key = opening
                self._opening_key = key
                book_result = SearchResult(
                    move=move,
                    score=0,
                    depth=0,
                    nodes=0,
                    elapsed_ms=0,
                    scores={move: 0},
                )
                QTimer.singleShot(
                    240, lambda: self._apply_ai_result(book_result, token)
                )
                return
        limits = difficulty(level).limits()
        worker = AIWorker(self.game.board.copy(), limits, token, "ai", self, self._engine)
        self._worker = worker
        self._workers.add(worker)
        worker.result_ready.connect(self._on_search_done)
        worker.finished.connect(lambda: self._workers.discard(worker))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_search_done(self, result, token: int, mode: str):
        if self._closing or token != self._ai_token:
            return
        if mode.startswith("hint"):
            self._worker = None
            self._set_busy(False)
            if result is None or getattr(result, "move", None) is None:
                self._notify("没有找到合适的提示")
                self._refresh_all()
                return
            self.board.show_hint(result.move)
            try:
                notation = move_to_chinese(self.game.board, result.move)
            except Exception:
                notation = "一步好棋"
            self._notify(f"建议：{notation}")
            QTimer.singleShot(6500, self.board.clear_hint)
            self._refresh_all()
            return

        self._worker = None
        if "|error:" in mode:
            self._notify("电脑思考出错，已随机落子")
            self._set_busy(False)
            self._fallback_ai()
            return
        if result is None or getattr(result, "move", None) is None:
            self._set_busy(False)
            self._fallback_ai()
            return
        elapsed = int(getattr(result, "elapsed_ms", 0) or 0)
        delay = max(0, 380 - elapsed)
        QTimer.singleShot(delay, lambda: self._apply_ai_result(result, token))

    def _apply_ai_result(self, result, token: int):
        if self._closing or token != self._ai_token:
            return
        if self.game is None or self.game.is_over or not self.game.ai_turn:
            self._set_busy(False)
            self._refresh_all()
            return
        record = self.game.apply_move(
            result.move, by_player=False, elapsed_ms=getattr(result, "elapsed_ms", 0)
        )
        if record is None:
            self._set_busy(False)
            self._fallback_ai()
            return
        self._set_busy(False)
        self._play_move_sound(record)
        self._refresh_all()
        self._animate_move(record, self._after_move)

    def _fallback_ai(self):
        if self._closing or self.game is None or self.game.mode == "human":
            return
        if self.game.is_over or not self.game.ai_turn:
            return
        moves = self.game.board.legal_moves()
        if not moves:
            self._refresh_all()
            return
        move = random.choice(moves)
        record = self.game.apply_move(move, by_player=False, elapsed_ms=80)
        if record is None:
            return
        self._set_busy(False)
        self._play_move_sound(record)
        self._refresh_all()
        self._animate_move(record, self._after_move)

    # ------------------------------------------------------------------
    # 联机事件
    # ------------------------------------------------------------------
    def _begin_pending_move(self, uci: str):
        self._pending_move_uci = str(uci)
        self._pending_token += 1
        token = self._pending_token
        QTimer.singleShot(6000, lambda: self._pending_timeout(token))

    def _clear_pending_move(self, message: str = ""):
        self._pending_token += 1
        self._pending_move_uci = None
        if self._busy and self._busy_text.startswith("等待"):
            self._set_busy(False)
        if message:
            self._notify(str(message))

    def _pending_timeout(self, token: int):
        if token != self._pending_token or not self._pending_move_uci:
            return
        self._pending_move_uci = None
        self._set_busy(False)
        self._notify("房主未确认这步棋，请检查连接")

    def _on_network_reject(self, uci: str, reason: str):
        if not self._pending_move_uci or self._pending_move_uci != uci:
            return
        self._pending_move_uci = None
        self._pending_token += 1
        self._set_busy(False)
        self._notify(reason or "房主未接受这步棋")

    def _on_network_move(self, uci: str, side: str):
        if self.game is None or self.game.mode != "human" or self.game.is_over:
            if self.session is not None and self.session.is_host:
                self.session.send_reject(uci, "对局已结束")
            return
        side_int = RED if side == "red" else BLACK
        if self.game.board.side != side_int:
            if self.session is not None and self.session.is_host:
                self.session.send_reject(uci, "还没轮到你走棋")
            self._clear_pending_move("房主未接受这步棋，请等待同步")
            return
        try:
            move = move_from_uci(uci)
        except Exception:
            if self.session is not None and self.session.is_host:
                self.session.send_reject(uci, "走法格式无效")
            self._clear_pending_move("房主判定这步棋无效")
            return
        if not self.game.board.is_legal(move):
            if self.session is not None and self.session.is_host:
                self.session.send_reject(uci, "这步棋不合法")
            self._clear_pending_move("房主判定这步棋不合法")
            return
        record = self.game.apply_move(
            move, by_player=(side_int == self.game.player_side), elapsed_ms=0
        )
        if record is None:
            if self.session is not None and self.session.is_host:
                self.session.send_reject(uci, "这步棋无法应用")
            self._clear_pending_move("房主未能应用这步棋")
            return
        if self.session is not None and self.session.is_host:
            try:
                self.session.send_move(uci, side)
            except Exception:
                pass
        self._clear_pending_move()
        self._set_busy(False)
        self._play_move_sound(record)
        self._refresh_all()
        self._animate_move(record, self._after_move)

    def _on_network_resign(self, side: str):
        if self.game is None or self.game.mode != "human" or self.game.is_over:
            return
        side_int = RED if side == "red" else BLACK
        if side_int == self.game.player_side:
            return
        self.game.resign(side_int)
        self._set_busy(False)
        self._finish_game()

    def _on_peer_left(self, reason: str):
        if self.game is not None and self.game.mode == "human" and not self.game.is_over:
            self.game.result = GameResult(None, "disconnect", "对局中断 · 对方已离开")
            self._set_busy(False)
            self._finish_game()
            return
        if self.game is None and self._online_dialog is not None:
            self._online_dialog.set_error(reason or "对方已离开")
        else:
            self._notify(reason or "对方已离开")

    def _on_network_error(self, message: str):
        if self.game is None and self._online_dialog is not None:
            self._online_dialog.set_error(message)
        else:
            self._notify(f"联机错误：{message}")

    def _close_session(self):
        session = self.session
        self.session = None
        if session is None:
            return
        try:
            session.blockSignals(True)
            session.close(notify=True)
        except Exception:
            pass
        session.deleteLater()

    # ------------------------------------------------------------------
    # 结束、分析、保存
    # ------------------------------------------------------------------
    def _finish_game(self):
        if self.game is None or not self.game.is_over or self._finish_started:
            return
        self.board.stop_move_animation()
        self._finish_started = True
        self._pending_move_uci = None
        self._pending_token += 1
        self._busy = False
        self._busy_text = ""
        self._stop_clock()
        self.board.set_interactive(False)
        self._play_result_sound()
        self._refresh_all()
        if self.game.result is not None and self.game.result.reason == "abandoned":
            return
        if self.game.mode == "human":
            record = self._persist_result(None)
            self._analysis_active = False
            self._refresh_all()
            if record and not self._result_dialog_shown:
                self._show_game_over(record)
            return
        if self.game.move_count == 0:
            record = self._persist_result(None)
            self._analysis_active = False
            self._refresh_all()
            if record and not self._result_dialog_shown:
                self._show_game_over(record)
            return
        self._analysis_active = True
        self._analysis_token += 1
        token = self._analysis_token
        worker = AnalysisWorker(
            self.game.initial_fen,
            [m.to_dict() for m in self.game.moves],
            self.game.player_side,
            token,
            self,
        )
        self._analysis_worker = worker
        self._workers.add(worker)
        worker.analysis_ready.connect(self._on_analysis_done)
        worker.finished.connect(lambda: self._workers.discard(worker))
        worker.finished.connect(worker.deleteLater)
        worker.start()
        self._refresh_all()

    def _on_analysis_done(self, analysis, token: int):
        if self._closing or token != self._analysis_token:
            return
        self._analysis_worker = None
        self._analysis_active = False
        self._analysis = analysis or {}
        record = self._persist_result(self._analysis)
        self._refresh_all()
        if record and not self._result_dialog_shown:
            self._show_game_over(record)

    def _persist_result(self, analysis) -> Optional[Dict]:
        if self._persisted_record is not None:
            return self._persisted_record
        if self.game is None or self.game.result is None:
            return None
        result = self.game.result
        analysis = analysis or {}
        human = self.game.mode == "human"
        rating_before = None
        rating_after = None
        if not human and result.reason != "abandoned" and not self._rating_applied:
            score = (
                1.0 if result.winner == self.game.player_side
                else 0.0 if result.winner is not None else 0.5
            )
            opponent = difficulty(_safe_level(self.game.ai_level)).rating
            info = self.profile.record_result(
                opponent,
                score,
                self.game.ai_level,
                accuracy=analysis.get("accuracy"),
                quality_rating=analysis.get("quality_rating"),
                acpl=analysis.get("acpl"),
                blunders=analysis.get("blunders"),
                moves_count=len(self.game.moves),
                opening_key=self._opening_key or None,
            )
            rating_before = info["before"]
            rating_after = info["after"]
            self._rating_applied = True
        record = self.game.build_record(
            rating_before=rating_before,
            rating_after=rating_after,
            accuracy=analysis.get("accuracy"),
            acpl=analysis.get("acpl"),
            blunders=analysis.get("blunders"),
            note="真人对战" if human else ("自动强度" if self.game.auto_mode else ""),
        )
        saved = False
        if bool(self.config.get("auto_save", True)):
            path = self.history.save_record(record)
            saved = path is not None
            if not saved:
                self._notify("棋谱保存失败，请检查 records 目录权限")
        else:
            record["note"] = (record.get("note") or "") + " · 未自动保存棋谱"
        self._record_saved = saved
        self._persisted_record = record
        self._update_players()
        return record

    def _archive_abandoned(self):
        if self.game is None or not self.game.moves or self._persisted_record is not None:
            return
        if self.game.result is None:
            self.game.abandon()
        record = self.game.build_record()
        saved = False
        if bool(self.config.get("auto_save", True)):
            saved = self.history.save_record(record) is not None
        self._persisted_record = record
        self._record_saved = saved
        self._rating_applied = True
        self._result_dialog_shown = True
        self._finish_started = True
        self._analysis_active = False

    def _show_game_over(self, record: Dict):
        if self._closing or self._result_dialog_shown:
            return
        self._result_dialog_shown = True
        next_level = self.profile.auto_level(10) if record.get("auto_mode") else None
        dialog = GameOverDialog(
            record, self.game.player_side, next_level, self
        )
        dialog.exec_()
        action = dialog.action
        side = self.game.player_side
        level = self.game.ai_level
        auto = self.game.auto_mode
        if action == "again":
            if auto:
                level = self.profile.auto_level(10)
            self._start_new_game(show_dialog=False, side=side, level=level, auto=auto)
        elif action == "history":
            self._open_history()

    # ------------------------------------------------------------------
    # 复盘
    # ------------------------------------------------------------------
    def _review_game_at(self, index: int) -> Game:
        record = self._review_record or {}
        game = Game(
            player_side=self._review_player_side,
            ai_level=_safe_level(record.get("ai_level", 3)),
            auto_mode=bool(record.get("auto_mode", False)),
            player_name=record.get("player_name", "棋手"),
            ai_name=record.get("ai_name", "电脑"),
            initial_fen=self._review_initial_fen,
            mode=record.get("mode", "ai"),
        )
        moves = record.get("moves") or []
        for item in moves[:index]:
            try:
                move = move_from_uci(str(item.get("uci", "")))
            except Exception:
                break
            by_player = item.get("side") == (
                "red" if self._review_player_side == RED else "black"
            )
            rec = game.apply_move(
                move, by_player=by_player, elapsed_ms=int(item.get("elapsed_ms", 0) or 0)
            )
            if rec is None:
                break

        total = max(0, self._review_total)
        if index >= total:
            result = record.get("result") or {}
            winner = (
                RED if result.get("winner") == "red"
                else BLACK if result.get("winner") == "black" else None
            )
            game.result = GameResult(
                winner, result.get("reason", "review"), result.get("text", "复盘")
            )
            try:
                game.ended_at = datetime.fromisoformat(record.get("ended_at", ""))
            except Exception:
                game.ended_at = datetime.now()
        else:
            game.result = None
        ratio = (index / total) if total else 1.0
        game._ended_perf = game._started_perf + self._review_duration * ratio
        return game

    def _update_review_bar(self):
        total = max(0, self._review_total)
        index = max(0, min(self._review_index, total))
        self.review_label.setText(f"第 {index} / {total} 手")
        self.review_prev_btn.setEnabled(index > 0)
        self.review_next_btn.setEnabled(index < total)
        if hasattr(self, "_review_prev_shortcut"):
            self._review_prev_shortcut.setEnabled(self.review_mode and index > 0)
            self._review_next_shortcut.setEnabled(self.review_mode and index < total)

    def _show_review_ply(self, index: int):
        if not self.review_mode or self._review_full_game is None:
            return
        index = max(0, min(int(index), max(0, self._review_total)))
        self._review_index = index
        self.game = self._review_game_at(index)
        self.board.set_game(self.game)
        self.board.set_orientation(self._review_player_side)
        self.board.set_show_hints(False)
        self.board.set_show_last_move(False)
        self._refresh_all()
        self._stop_clock()
        self._update_review_bar()

    def _review_prev(self):
        if not self.review_mode:
            return
        self._show_review_ply(self._review_index - 1)

    def _review_next(self):
        if not self.review_mode:
            return
        self._show_review_ply(self._review_index + 1)

    def _load_replay(self, record: Dict):
        try:
            player_side = RED if record.get("player_side") == "red" else BLACK
            initial = record.get("initial_fen") or None
        except Exception:
            self._notify("这局棋谱无法复盘")
            return

        self._cancel_workers(wait=False)
        self.review_mode = True
        self._review_record = record
        self._review_player_side = player_side
        self._review_initial_fen = initial
        self._review_duration = int(record.get("duration_seconds", 0) or 0)
        self._review_total = len(record.get("moves") or [])
        self._review_index = 0
        self._review_full_game = self._review_game_at(self._review_total)
        self._busy = False
        self._busy_text = ""
        self._analysis_active = False
        self._analysis = None
        self._finish_started = True
        self._result_dialog_shown = True
        self._rating_applied = True
        self._persisted_record = record
        self._record_saved = True
        self.review_bar.show()
        self._review_prev_shortcut.setEnabled(True)
        self._review_next_shortcut.setEnabled(True)
        self._show_review_ply(0)
        self._notify("已进入复盘模式 · 使用 ← / → 逐手回放")

    # ------------------------------------------------------------------
    # 状态刷新
    # ------------------------------------------------------------------
    def _refresh_all(self):
        if self.game is None:
            return
        self.board.update()
        self._update_players()
        self._refresh_moves()
        self._update_status()
        self._refresh_controls()
        self._update_spinner()

    def _refresh_interactivity(self):
        if self.game is None:
            self.board.set_interactive(False)
            return
        self.board.set_interactive(
            not self.review_mode
            and not self.game.is_over
            and not self._busy
            and not self._analysis_active
            and self.game.player_turn
        )

    def _update_players(self):
        if self.game is None:
            return
        active = not (self.game.is_over or self.review_mode or self._analysis_active)
        player_active = active and self.game.player_turn
        ai_active = active and self.game.ai_turn
        if self.game.mode == "human":
            opponent_name = str(self.game.ai_name or "对手")
            self.ai_row.set_name(opponent_name)
            self.ai_row.set_side(self.game.ai_side)
            self.ai_row.set_subtitle(
                f"对手 · 真人 · 执{'红' if self.game.ai_side == RED else '黑'}"
            )
            self.player_row.set_name(str(self.game.player_name or self.config.get("player_name", "棋手")))
            self.player_row.set_side(self.game.player_side)
            self.player_row.set_subtitle(
                f"你 · 真人 · 执{'红' if self.game.player_side == RED else '黑'}"
            )
            self.player_row.set_active(player_active)
            self.ai_row.set_active(ai_active)
            self.player_row.set_badge("行棋中" if player_active else "", "BadgeGreen")
            self.ai_row.set_badge("行棋中" if ai_active else "", "BadgeGreen")
            return
        level = _safe_level(self.game.ai_level)
        info = difficulty(level)
        auto_suffix = " · 自动" if self.game.auto_mode else ""
        self.ai_row.set_name("电脑")
        self.ai_row.set_side(self.game.ai_side)
        self.ai_row.set_subtitle(f"Lv.{level} {info.name} · 评分 {info.rating}{auto_suffix}")
        player_name = str(self.game.player_name or self.config.get("player_name", "棋手"))
        self.player_row.set_name(player_name)
        self.player_row.set_side(self.game.player_side)
        self.player_row.set_subtitle(
            f"你 · 执{'红' if self.game.player_side == RED else '黑'} · 评分 {self.profile.rating}"
        )
        self.player_row.set_active(player_active)
        self.ai_row.set_active(ai_active)
        if player_active:
            self.player_row.set_badge("分析中" if self._busy else "行棋中", "BadgeGreen")
        else:
            self.player_row.set_badge("")
        if ai_active:
            self.ai_row.set_badge("思考中" if self._busy else "行棋中", "Badge" if self._busy else "BadgeGreen")
        else:
            self.ai_row.set_badge("")

    def _update_status(self):
        if self.game is None:
            return
        if self.review_mode:
            result = (self._review_record or {}).get("result") or {}
            total = max(0, self._review_total)
            index = max(0, min(self._review_index, total))
            self.status_label.setText("复盘模式")
            if index <= 0:
                self.turn_label.setText("初始局面")
                self.detail_label.setText(f"共 {total} 手 · 使用 ← / → 逐手回放")
            elif index >= total:
                self.turn_label.setText(result.get("text") or "终局")
                self.detail_label.setText(f"第 {index} / {total} 手 · ← 上一步")
            else:
                last = self.game.moves[-1] if self.game and self.game.moves else None
                self.turn_label.setText(f"第 {index} / {total} 手")
                if last is not None:
                    self.detail_label.setText(
                        f"上一步：{last.zh}（{'红' if last.side == RED else '黑'}）"
                        " · 使用 ← / → 逐手回放"
                    )
                else:
                    self.detail_label.setText(f"共 {total} 手 · 使用 ← / → 逐手回放")
            self._set_alert(False)
            self._set_mode_badge("复盘", "Badge")
            self._clock_tick()
            return

        if self._analysis_active:
            self.status_label.setText("正在分析对局…")
            result = self.game.result
            self.turn_label.setText(result.text if result else "对局结束")
            self.detail_label.setText("计算准确率与评分变化，请稍候…")
            self._set_alert(False)
            self._set_mode_badge("分析中", "Badge")
            return

        if self.game.is_over:
            result = self.game.result
            self.status_label.setText(result.text if result else "对局结束")
            self.turn_label.setText("对局结束")
            self.detail_label.setText(
                f"共 {len(self.game.moves)} 手 · 用时 {_fmt_duration(self.game.elapsed_seconds())}"
            )
            self._set_alert(False)
            self._set_mode_badge("已结束", "Badge")
            self._clock_tick()
            return

        side_name = "红方" if self.game.board.side == RED else "黑方"
        checking = self.game.board.in_check()
        if self.game.mode == "human":
            if self._busy:
                self.status_label.setText(self._busy_text or "等待对方…")
                self._set_alert(False)
            elif checking:
                self.status_label.setText("将军！请应将")
                self._set_alert(True)
            elif self.game.player_turn:
                self.status_label.setText("轮到你走棋")
                self._set_alert(False)
            else:
                self.status_label.setText("等待对方走棋")
                self._set_alert(False)
            self.turn_label.setText(
                f"第 {len(self.game.moves) // 2 + 1} 回合 · {side_name}行棋"
            )
            if not self.game.moves:
                detail = f"真人对战 · 对手 {self.game.ai_name}"
            else:
                last = self.game.moves[-1]
                detail = f"上一步：{last.zh}（{'红' if last.side == RED else '黑'}）"
                if checking:
                    detail += " · 请应将"
            self.detail_label.setText(detail)
            self._set_mode_badge("真人对战", "Badge")
            self._clock_tick()
            return

        if self._busy:
            self.status_label.setText(self._busy_text or "请稍候…")
            self._set_alert(False)
        elif checking:
            self.status_label.setText("将军！请应将")
            self._set_alert(True)
        elif self.game.player_turn:
            self.status_label.setText("轮到你走棋")
            self._set_alert(False)
        else:
            self.status_label.setText("电脑行棋")
            self._set_alert(False)

        self.turn_label.setText(
            f"第 {len(self.game.moves) // 2 + 1} 回合 · {side_name}行棋"
        )
        if not self.game.moves:
            detail = "点击棋子，开始对局"
        else:
            last = self.game.moves[-1]
            detail = f"上一步：{last.zh}（{'红' if last.side == RED else '黑'}）"
            if checking:
                detail += " · 请应将"
        self.detail_label.setText(detail)
        if self.game.auto_mode:
            self._set_mode_badge(f"自动 Lv.{self.game.ai_level}", "BadgeGreen")
        else:
            self._set_mode_badge("人机对战", "Badge")
        self._clock_tick()

    def _set_alert(self, alert: bool):
        value = "true" if alert else "false"
        if self.status_label.property("alert") != value:
            self.status_label.setProperty("alert", value)
            self.status_label.style().unpolish(self.status_label)
            self.status_label.style().polish(self.status_label)

    def _set_mode_badge(self, text: str, kind: str):
        if self.mode_badge.objectName() != kind:
            self.mode_badge.setObjectName(kind)
            self.mode_badge.style().unpolish(self.mode_badge)
            self.mode_badge.style().polish(self.mode_badge)
        self.mode_badge.setText(text)

    def _refresh_moves(self):
        if self.game is None:
            return
        if self.review_mode and self._review_full_game is not None:
            source_game = self._review_full_game
            last_ply = self._review_index
            count_text = f"共 {self._review_total} 手"
        else:
            source_game = self.game
            last_ply = self.game.moves[-1].ply if self.game.moves else -1
            count_text = f"{len(self.game.moves)} 手"
        pairs = source_game.move_pairs()
        self.move_table.setRowCount(0)
        current_item = None
        for number, red, black in pairs:
            row = self.move_table.rowCount()
            self.move_table.insertRow(row)
            self.move_table.setRowHeight(row, 24)
            number_item = QTableWidgetItem(str(number))
            number_item.setForeground(QColor("#8A8A8A"))
            number_item.setTextAlignment(Qt.AlignCenter)
            self.move_table.setItem(row, 0, number_item)
            for col, record in ((1, red), (2, black)):
                item = QTableWidgetItem(record.zh if record else "")
                item.setTextAlignment(Qt.AlignCenter)
                if record:
                    item.setToolTip(
                        f"{record.uci} · {record.elapsed_ms} ms"
                    )
                    item.setForeground(
                        QColor("#B8322A") if record.side == RED else QColor("#202020")
                    )
                    if record.ply == last_ply:
                        item.setBackground(QColor("#FFF3E0"))
                        current_item = item
                self.move_table.setItem(row, col, item)
        self.move_count_label.setText(count_text)
        if self.review_mode:
            if current_item is not None:
                self.move_table.scrollToItem(
                    current_item, QAbstractItemView.PositionAtCenter
                )
            else:
                self.move_table.scrollToTop()
        else:
            self.move_table.scrollToBottom()

    def _refresh_controls(self):
        if self.game is None:
            return
        human = self.game.mode == "human"
        auto = bool(self.game.auto_mode)
        self.level_combo.blockSignals(True)
        if human:
            self.level_combo.setCurrentIndex(0)
        else:
            index = self.level_combo.findData(0 if auto else _safe_level(self.game.ai_level))
            self.level_combo.setCurrentIndex(max(0, index))
        self.level_combo.blockSignals(False)
        self.level_combo.setEnabled(not human and not self.review_mode)
        self.level_combo.setVisible(not human)
        self.auto_hint.setVisible(not human)
        self.level_title.setText("联机对局" if human else "电脑强度")
        if human:
            self.auto_hint.setText("真人对战 · 强度设置不适用")
        elif auto:
            prediction = self.profile.data.get("ml", {}).get("last_prediction")
            suffix = f" · 表现评分 {int(prediction)}" if prediction else ""
            self.auto_hint.setText(
                f"自动强度 · 当前 Lv.{self.game.ai_level}{suffix}，按模型评估调整"
            )
        else:
            self.auto_hint.setText("固定强度，可在上方下拉栏调整")
        self.auto_hint.setToolTip(self.profile.ml_summary())
        self.undo_btn.setEnabled(
            not human and bool(self.game.moves) and not self.game.is_over
            and not self.review_mode and not self._analysis_active
        )
        self.hint_btn.setEnabled(
            not human and self.game.player_turn and not self.game.is_over
            and not self.review_mode and not self._busy and not self._analysis_active
        )
        self.resign_btn.setEnabled(
            bool(self.game.moves) and not self.game.is_over
            and not self.review_mode and not self._analysis_active
        )
        self.new_btn.setText("退出房间" if human else "新对局")
        self._refresh_interactivity()

    def _update_spinner(self):
        if self._busy or self._analysis_active:
            self.spinner.start()
        else:
            self.spinner.stop()

    def _set_busy(self, value: bool, text: str = ""):
        self._busy = bool(value)
        self._busy_text = text if value else ""
        self._update_spinner()
        self._refresh_interactivity()
        self._update_status()
        self._update_players()
        self._refresh_controls()

    def _set_analysis_active(self, value: bool):
        self._analysis_active = bool(value)
        self._update_spinner()
        self._refresh_interactivity()
        self._update_status()
        self._update_players()
        self._refresh_controls()

    # ------------------------------------------------------------------
    # 时钟与音效
    # ------------------------------------------------------------------
    def _start_clock(self):
        if not self._clock.isActive():
            self._clock.start()
        self._clock_tick()

    def _stop_clock(self):
        self._clock.stop()
        self._clock_tick()

    def _clock_tick(self):
        if self.review_mode:
            self.clock_label.setText(_fmt_duration(self._review_duration))
        elif self.game is not None:
            self.clock_label.setText(_fmt_duration(self.game.elapsed_seconds()))

    def _play_move_sound(self, record):
        if self.game is None:
            return
        if record.captured:
            self.sound.play("capture")
        elif self.game.board.in_check():
            self.sound.play("check")
        else:
            self.sound.play("move")

    def _play_result_sound(self):
        if self.game is None or self.game.result is None:
            return
        if self.game.result.winner == self.game.player_side:
            self.sound.play("win")
        elif self.game.result.winner is None:
            self.sound.play("select")
        else:
            self.sound.play("lose")

    # ------------------------------------------------------------------
    # 设置、棋谱、对话
    # ------------------------------------------------------------------
    def _open_settings(self):
        dialog = SettingsDialog(self.config, self.profile, self)
        if dialog.exec_() != QDialog.Accepted:
            return
        if self.game is not None:
            self.game.player_name = str(self.config.get("player_name", "棋手"))
        self.board.set_show_hints(bool(self.config.get("show_hints", True)))
        self.board.set_show_last_move(bool(self.config.get("show_last_move", True)))
        self.board.set_animations_enabled(bool(self.config.get("animations", True)))
        self.sound.set_enabled(bool(self.config.get("sound", True)))
        self.history.limit = max(20, int(self.config.get("records_limit", 300)))
        self._refresh_all()
        self._notify("设置已保存")

    def _open_history(self):
        dialog = HistoryDialog(self.history, self.profile, self)
        dialog.exec_()
        record = dialog.chosen_record
        if not record:
            return
        if self.game and self.game.moves and not self.game.is_over and not self.review_mode:
            if not MessageDialog.confirm(
                self,
                "进入复盘",
                "进入复盘会结束当前对局并保存为「未完成」棋谱，是否继续？",
                confirm_text="进入复盘",
            ):
                return
            self._archive_abandoned()
        elif self.game and self.game.is_over and not self._rating_applied and not self.review_mode:
            self._persist_result(self._analysis)
        if self.game is not None and self.game.mode == "human":
            self._close_session()
        self._load_replay(record)

    def _on_level_selected(self, _index: int):
        if self._loading or self.game is None or self.review_mode:
            return
        if self.game.mode == "human":
            return
        data = int(self.level_combo.currentData() or 0)
        if data == 0:
            self.game.auto_mode = True
            level = _safe_level(self.profile.auto_level(10))
            self.game.ai_level = level
            self.config.set("auto_strength", True)
            self._notify(f"自动强度已开启 · 当前 Lv.{level} {difficulty(level).name}")
        else:
            level = _safe_level(data)
            self.game.auto_mode = False
            self.game.ai_level = level
            self.config.set("auto_strength", False)
            self.config.set("difficulty", level)
            self._notify(f"电脑强度：Lv.{level} {difficulty(level).name}")
        self.config.save()
        self._refresh_all()

    def _notify(self, text: str):
        if hasattr(self, "toast") and not self._closing:
            self.toast.show_message(text)

    # ------------------------------------------------------------------
    # 工作线程清理与关闭
    # ------------------------------------------------------------------
    def _cancel_ai(self):
        worker = self._worker
        self._worker = None
        self._ai_token += 1
        if worker is not None:
            worker.cancel()
            worker.wait(1500)
            self._workers.discard(worker)
        self._busy = False
        self._busy_text = ""
        self._update_spinner()

    def _cancel_analysis(self, wait: bool = False):
        worker = self._analysis_worker
        self._analysis_worker = None
        self._analysis_token += 1
        if worker is not None:
            worker.cancel()
            if wait:
                worker.wait(2200)
            self._workers.discard(worker)
        self._analysis_active = False

    def _cancel_workers(self, wait: bool = False):
        self._cancel_ai()
        self._cancel_analysis(wait=wait)

    def closeEvent(self, event):
        if self._closing:
            event.accept()
            return
        if (
            self.game is not None
            and self.game.moves
            and not self.game.is_over
            and not self.review_mode
        ):
            if not MessageDialog.confirm(
                self,
                "退出游戏",
                "当前对局尚未结束，退出后会保存为「未完成」棋谱。确定退出吗？",
                confirm_text="退出",
            ):
                event.ignore()
                return
        self._closing = True
        self.board.stop_move_animation()
        try:
            if self.game is not None and not self.review_mode:
                if self.game.is_over and not self._rating_applied:
                    self._persist_result(self._analysis)
                elif not self.game.is_over and self.game.moves:
                    self._archive_abandoned()
            self._close_session()
            self._save_geometry()
            self._cancel_workers(wait=True)
        except Exception:
            pass
        event.accept()
