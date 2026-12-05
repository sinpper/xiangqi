"""配置与本地路径管理。

配置默认保存在游戏本体目录下的 config/config.json，使用 JSON 格式。
开发运行时“游戏本体目录”是项目根目录；打包后是可执行文件所在目录。
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional


def game_root() -> Path:
    """移动端数据根目录。

    桌面调试默认使用 mobile/ 目录；Android 上由 MobileApp 在启动时把
    XIANGQI_HOME 指向 App.user_data_dir，避免写入只读 APK 目录。
    """
    env = os.environ.get("XIANGQI_HOME")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent.parent


DEFAULT_CONFIG: Dict[str, Any] = {
    "version": 1,
    "player_name": "棋手",
    "difficulty": 3,
    "auto_strength": False,
    "player_side": "red",
    "online_port": 8765,
    "sound": True,
    "animations": True,
    "show_hints": True,
    "show_last_move": True,
    "auto_save": True,
    "records_limit": 300,
    "window": {
        "width": 1280,
        "height": 840,
        "x": None,
        "y": None,
        "maximized": False,
    },
}


def _deep_merge(base: Dict[str, Any], incoming: Any) -> Dict[str, Any]:
    result = copy.deepcopy(base)
    if not isinstance(incoming, dict):
        return result
    for key, value in incoming.items():
        if key not in result:
            continue
        if isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        elif isinstance(result[key], bool):
            if isinstance(value, bool):
                result[key] = value
        elif isinstance(result[key], int):
            if isinstance(value, int) and not isinstance(value, bool):
                result[key] = value
        elif isinstance(result[key], str):
            if isinstance(value, str):
                result[key] = value
        elif result[key] is None:
            result[key] = value
    return result


class Config:
    def __init__(self, path: Optional[Path] = None):
        self.root = game_root()
        self.path = Path(path) if path else self.root / "config" / "config.json"
        self.data: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.save()
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.data = _deep_merge(DEFAULT_CONFIG, raw)
        except Exception:
            # 配置损坏时备份，避免直接丢掉用户文件
            try:
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                backup = self.path.with_name(f"config.broken-{stamp}.json")
                self.path.replace(backup)
            except OSError:
                pass
            self.data = copy.deepcopy(DEFAULT_CONFIG)
            self.save()

    def get(self, key: str, default: Any = None) -> Any:
        value: Any = self.data
        for part in key.split("."):
            if not isinstance(value, dict) or part not in value:
                return default
            value = value[part]
        return value

    def set(self, key: str, value: Any) -> None:
        parts = key.split(".")
        node = self.data
        for part in parts[:-1]:
            if part not in node or not isinstance(node[part], dict):
                node[part] = {}
            node = node[part]
        node[parts[-1]] = value

    def update(self, values: Dict[str, Any]) -> None:
        for key, value in values.items():
            self.set(key, value)

    def save(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data["version"] = 1
        tmp_name = None
        try:
            fd, tmp_name = tempfile.mkstemp(
                prefix=".config-", suffix=".tmp", dir=str(self.path.parent)
            )
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(self.data, fh, ensure_ascii=False, indent=2)
                fh.write("\n")
            os.replace(tmp_name, self.path)
            return True
        except Exception:
            if tmp_name:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
            return False


def load_config(path: Optional[Path] = None) -> Config:
    return Config(path)
