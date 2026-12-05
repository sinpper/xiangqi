"""应用入口。"""
from __future__ import annotations

import ctypes
import os
import sys
import traceback
from datetime import datetime

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QMessageBox

from .config import game_root
from .ui.main_window import MainWindow
from .ui.theme import app_icon, apply_theme


def _write_crash_log(text: str) -> str:
    try:
        directory = game_root() / "config"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "error.log"
        with open(path, "a", encoding="utf-8") as stream:
            stream.write(f"\n[{datetime.now().isoformat(timespec='seconds')}]\n{text}\n")
        return str(path)
    except Exception:
        return ""


def _excepthook(exc_type, exc_value, exc_tb):
    text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    path = _write_crash_log(text)
    try:
        QMessageBox.critical(
            None,
            "中国象棋 · 运行错误",
            f"程序遇到未处理的错误：\n\n{exc_value}\n\n"
            + (f"详细信息已写入：\n{path}" if path else "详细信息已输出到控制台。"),
        )
    except Exception:
        pass
    sys.__excepthook__(exc_type, exc_value, exc_tb)


def main() -> int:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "LocalGames.Xiangqi.1"
            )
        except Exception:
            pass

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName("中国象棋")
    app.setApplicationDisplayName("中国象棋")
    app.setOrganizationName("LocalGames")
    app.setWindowIcon(app_icon())
    apply_theme(app)
    sys.excepthook = _excepthook

    window = MainWindow()
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
