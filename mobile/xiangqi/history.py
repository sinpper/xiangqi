"""本地棋力档案与对局记录。"""
from __future__ import annotations

import copy
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import learning
from .config import game_root
from .constants import START_FEN


_RECORD_MARK = "xq2"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _iso_from_timestamp(value: Any) -> str:
    try:
        return datetime.fromtimestamp(int(value)).isoformat(timespec="seconds")
    except (TypeError, ValueError, OSError, OverflowError):
        return _now()


def _result_text(winner: Optional[str], reason: str) -> str:
    if reason == "abandoned":
        return "未完成"
    if reason == "disconnect":
        return "对局中断 · 对方已离开"
    if reason == "repetition":
        return "和棋 · 三次重复局面"
    if reason == "sixty_move":
        return "和棋 · 60 回合自然限着"
    side = "红方" if winner == "r" else "黑方" if winner == "b" else ""
    if not side:
        return "和棋"
    label = {
        "checkmate": "绝杀",
        "stalemate": "困毙",
        "resign": "认输",
    }.get(reason, "胜")
    return f"{side}胜 · {label}"


def _move_string(moves: Any) -> str:
    """把着法压成无分隔的 UCI 串；异常着法用 | 分隔以保数据。"""
    if isinstance(moves, str):
        return moves
    ucis: List[str] = []
    for item in moves or []:
        if isinstance(item, str):
            uci = item
        elif isinstance(item, dict):
            uci = str(item.get("uci", ""))
        else:
            uci = ""
        ucis.append(uci)
    if all(len(uci) == 4 for uci in ucis):
        return "".join(ucis)
    return "|".join(ucis)


def _encode_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """把内存中的完整记录编码成体积优先的单行结构。"""
    if record.get("f") == _RECORD_MARK:
        return dict(record)
    ended = record.get("ended_at")
    try:
        ended_dt = datetime.fromisoformat(str(ended)) if ended else datetime.now()
    except (TypeError, ValueError):
        ended_dt = datetime.now()
    try:
        duration = max(0, int(record.get("duration_seconds", 0) or 0))
    except (TypeError, ValueError):
        duration = 0
    result = record.get("result") or {}
    winner = result.get("winner")
    winner_code = "r" if winner == "red" else "b" if winner == "black" else None
    mode = "human" if str(record.get("mode", "ai")) == "human" else "ai"
    payload: Dict[str, Any] = {
        "f": _RECORD_MARK,
        "t": int(ended_dt.timestamp()),
        "d": duration,
        "s": "r" if str(record.get("player_side", "red")).lower() in ("red", "0") else "b",
        "r": [winner_code, str(result.get("reason", ""))],
    }
    if mode == "human":
        payload["md"] = "h"
    else:
        payload["lv"] = int(record.get("ai_level", 3) or 3)
    if record.get("auto_mode"):
        payload["au"] = 1
    for key, source in (("rb", "rating_before"), ("ra", "rating_after")):
        value = record.get(source)
        if value is not None:
            payload[key] = int(value)
    accuracy = record.get("accuracy")
    if accuracy is not None:
        payload["ac"] = round(float(accuracy), 1)
    acpl = record.get("acpl")
    if acpl is not None:
        payload["ap"] = round(float(acpl), 1)
    blunders = record.get("blunders")
    if blunders is not None:
        payload["bl"] = int(blunders)
    initial = record.get("initial_fen")
    if initial and initial != START_FEN:
        payload["if"] = initial
    moves = _move_string(record.get("moves"))
    if moves:
        payload["m"] = moves
    player_name = record.get("player_name")
    if player_name and player_name != "棋手":
        payload["pn"] = str(player_name)
    ai_name = record.get("ai_name")
    if mode == "human":
        if ai_name and ai_name != "对手":
            payload["an"] = str(ai_name)
    elif ai_name and ai_name != "电脑":
        payload["an"] = str(ai_name)
    note = record.get("note")
    if note:
        payload["nt"] = str(note)
    return payload


def _decode_record(data: Dict[str, Any], record_id: str) -> Dict[str, Any]:
    """把单行结构还原成 UI/复盘使用的记录结构。"""
    ended_ts = data.get("t")
    ended_at = _iso_from_timestamp(ended_ts)
    try:
        duration = max(0, int(data.get("d", 0) or 0))
    except (TypeError, ValueError):
        duration = 0
    started_at = _iso_from_timestamp(int(ended_ts) - duration) if ended_ts is not None else ended_at
    winner_code, reason = (data.get("r") or [None, ""])[:2]
    winner = "red" if winner_code == "r" else "black" if winner_code == "b" else None
    initial = str(data.get("if") or START_FEN)
    initial_side = "black" if len(initial.split()) > 1 and initial.split()[1] == "b" else "red"
    raw_moves = data.get("m") or ""
    if isinstance(raw_moves, list):
        parts = [str(item) for item in raw_moves]
    elif "|" in raw_moves:
        parts = raw_moves.split("|")
    else:
        parts = [raw_moves[i : i + 4] for i in range(0, len(raw_moves), 4)]
    moves = []
    for index, uci in enumerate(parts):
        if not uci:
            continue
        side = initial_side if index % 2 == 0 else ("black" if initial_side == "red" else "red")
        moves.append({"uci": uci, "side": side, "elapsed_ms": 0})
    rating_before = data.get("rb")
    rating_after = data.get("ra")
    rating_before = int(rating_before) if rating_before is not None else None
    rating_after = int(rating_after) if rating_after is not None else None
    mode = "human" if data.get("md") == "h" else "ai"
    return {
        "format": "xiangqi-record",
        "version": 2,
        "id": record_id,
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_seconds": duration,
        "mode": mode,
        "player_side": "red" if data.get("s", "r") == "r" else "black",
        "player_name": str(data.get("pn") or "棋手"),
        "ai_name": str(data.get("an") or ("对手" if mode == "human" else "电脑")),
        "ai_level": 0 if mode == "human" else int(data.get("lv", 3) or 3),
        "auto_mode": bool(data.get("au")),
        "result": {
            "winner": winner,
            "reason": str(reason or ""),
            "text": _result_text(winner_code, str(reason or "")),
        },
        "rating_before": rating_before,
        "rating_after": rating_after,
        "rating_delta": (
            rating_after - rating_before
            if rating_before is not None and rating_after is not None
            else None
        ),
        "accuracy": data.get("ac"),
        "acpl": data.get("ap"),
        "blunders": data.get("bl"),
        "initial_fen": initial,
        "final_fen": "",
        "moves": moves,
        "note": str(data.get("nt") or ""),
    }


def _normalize_record(data: Dict[str, Any], record_id: str) -> Dict[str, Any]:
    record = dict(data)
    record.setdefault("format", "xiangqi-record")
    record.setdefault("id", record_id)
    record.setdefault("mode", "ai")
    record.setdefault("moves", [])
    result = record.get("result")
    if not isinstance(result, dict):
        record["result"] = {"winner": None, "reason": "", "text": ""}
    return record


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> bool:
    tmp_name = None
    try:
        fd, tmp_name = tempfile.mkstemp(
            prefix=".game-", suffix=".tmp", dir=str(path.parent)
        )
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp_name, path)
        return True
    except Exception:
        if tmp_name:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        return False


PROFILE_DEFAULT: Dict[str, Any] = {
    "version": 1,
    "player_name": "棋手",
    "rating": 1000,
    "peak_rating": 1000,
    "games": 0,
    "wins": 0,
    "draws": 0,
    "losses": 0,
    "win_streak": 0,
    "best_win_streak": 0,
    "last_auto_level": 2,
    "accuracy_history": [],
    "recent_results": [],
    "ml": {},
    "created_at": "",
    "updated_at": "",
}


class Profile:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.data: Dict[str, Any] = copy.deepcopy(PROFILE_DEFAULT)
        self.load()
        learning.ensure_ml(self.data)

    def load(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.data["created_at"] = _now()
            self.data["updated_at"] = _now()
            self.save()
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            for key, default in PROFILE_DEFAULT.items():
                if key in raw and isinstance(raw[key], type(default)):
                    self.data[key] = raw[key]
                elif key == "created_at" and raw.get(key):
                    self.data[key] = str(raw[key])
            self.data["rating"] = int(_clamp(float(self.data["rating"]), 400, 2400))
            self.data["peak_rating"] = int(
                _clamp(float(self.data["peak_rating"]), 400, 2400)
            )
            if not self.data["created_at"]:
                self.data["created_at"] = _now()
            learning.ensure_ml(self.data)
        except Exception:
            self.data = copy.deepcopy(PROFILE_DEFAULT)
            self.data["created_at"] = _now()
            self.data["updated_at"] = _now()
            learning.ensure_ml(self.data)
            self.save()

    def save(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data["updated_at"] = _now()
        tmp_name = None
        try:
            fd, tmp_name = tempfile.mkstemp(
                prefix=".profile-", suffix=".tmp", dir=str(self.path.parent)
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

    # ------------------------------------------------------------------
    # 属性
    # ------------------------------------------------------------------
    @property
    def rating(self) -> int:
        return int(self.data.get("rating", 1000))

    @property
    def games(self) -> int:
        return int(self.data.get("games", 0))

    @property
    def accuracy(self) -> Optional[float]:
        history = self.data.get("accuracy_history") or []
        if not history:
            return None
        values = [float(item.get("accuracy", 0)) for item in history[-10:]]
        return sum(values) / len(values) if values else None

    def auto_level(self, offset: int = 10) -> int:
        return learning.recommend_level(self.data, self.rating)

    def ml_summary(self) -> str:
        return learning.ml_summary(self.data)

    def record_result(
        self,
        opponent_rating: int,
        score: float,
        level: int,
        accuracy: Optional[float] = None,
        quality_rating: Optional[int] = None,
        acpl: Optional[float] = None,
        blunders: Optional[int] = None,
        moves_count: int = 0,
        opening_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        old = self.rating
        level = max(1, min(6, int(level or 3)))
        moves_count = max(1, int(moves_count or 1))
        blunder_rate = (
            _clamp(float(blunders) / moves_count, 0.0, 1.0)
            if blunders is not None
            else 0.0
        )
        features = learning.skill_features(
            acpl=acpl,
            accuracy=accuracy,
            blunder_rate=blunder_rate,
            score=score,
            moves=moves_count,
        )
        predicted = learning.predict_rating(self.data, features, fallback=old)
        expected = 1.0 / (1.0 + 10.0 ** ((opponent_rating - old) / 400.0))
        k = 32.0 if self.games < 15 else 24.0 if self.games < 40 else 16.0
        delta = k * (score - expected)
        if quality_rating is not None:
            delta += _clamp((quality_rating - old) * 0.10, -24.0, 26.0)
        # 学习模型的预测只做小幅校正，避免少量样本时评分剧烈跳动。
        delta += _clamp((predicted - old) * 0.12, -20.0, 20.0)
        gap = score - expected
        if gap > 0:
            delta = max(1.0, delta)
        elif gap < 0:
            delta = min(-1.0, delta)
        delta = int(round(_clamp(delta, -60.0, 60.0)))
        new_rating = int(_clamp(old + delta, 400, 2400))
        actual_delta = new_rating - old

        self.data["rating"] = new_rating
        self.data["peak_rating"] = max(int(self.data.get("peak_rating", old)), new_rating)
        self.data["games"] = self.games + 1
        if score > 0.5:
            self.data["wins"] = int(self.data.get("wins", 0)) + 1
            self.data["win_streak"] = int(self.data.get("win_streak", 0)) + 1
            self.data["best_win_streak"] = max(
                int(self.data.get("best_win_streak", 0)),
                int(self.data["win_streak"]),
            )
        elif score < 0.5:
            self.data["losses"] = int(self.data.get("losses", 0)) + 1
            self.data["win_streak"] = 0
        else:
            self.data["draws"] = int(self.data.get("draws", 0)) + 1
            self.data["win_streak"] = 0

        if accuracy is not None:
            entry = {
                "date": _now(),
                "accuracy": round(float(accuracy), 1),
                "acpl": round(float(acpl), 1) if acpl is not None else None,
            }
            history = list(self.data.get("accuracy_history") or [])
            history.append(entry)
            self.data["accuracy_history"] = history[-50:]

        result_label = "胜" if score > 0.5 else "负" if score < 0.5 else "和"
        recent = list(self.data.get("recent_results") or [])
        recent.append(
            {
                "date": _now(),
                "level": level,
                "opponent_rating": opponent_rating,
                "result": result_label,
                "delta": actual_delta,
                "rating": new_rating,
                "accuracy": round(float(accuracy), 1) if accuracy is not None else None,
            }
        )
        self.data["recent_results"] = recent[-30:]
        next_level = learning.observe_game(
            self.data,
            features,
            score,
            level,
            old,
            opponent_rating,
            opening_key=opening_key,
        )
        self.data["last_auto_level"] = next_level
        self.save()
        return {
            "before": old,
            "after": new_rating,
            "delta": actual_delta,
            "expected": expected,
            "auto_level": next_level,
            "predicted_rating": predicted,
        }


class HistoryStore:
    def __init__(self, root: Optional[Path] = None, limit: int = 300):
        self.root = Path(root) if root else game_root()
        self.records_dir = self.root / "records"
        self.games_dir = self.records_dir / "games"
        self.games_dir.mkdir(parents=True, exist_ok=True)
        self.limit = max(20, int(limit))
        self.profile = Profile(self.records_dir / "profile.json")
        self._compact_legacy_records()

    # ------------------------------------------------------------------
    # 记录读写
    # ------------------------------------------------------------------
    @staticmethod
    def _safe_id(record_id: str) -> bool:
        return bool(re.fullmatch(r"[A-Za-z0-9_-]{4,80}", str(record_id)))

    def _read_record(self, path: Path) -> Optional[Dict[str, Any]]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if not isinstance(data, dict):
            return None
        if data.get("f") == _RECORD_MARK:
            return _decode_record(data, path.stem)
        if data.get("format") != "xiangqi-record":
            return None
        return _normalize_record(data, path.stem)

    def _compact_legacy_records(self) -> None:
        """把旧版完整记录就地压缩；保留 mtime，避免影响淘汰顺序。"""
        for path in self.games_dir.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    continue
                if data.get("f") == _RECORD_MARK or data.get("format") != "xiangqi-record":
                    continue
                stat = path.stat()
                if _atomic_write_json(path, _encode_record(data)):
                    os.utime(path, (stat.st_atime, stat.st_mtime))
            except Exception:
                continue

    def save_record(self, record: Dict[str, Any]) -> Optional[Path]:
        record_id = str(record.get("id", ""))
        if not self._safe_id(record_id):
            return None
        self.games_dir.mkdir(parents=True, exist_ok=True)
        path = self.games_dir / f"{record_id}.json"
        if not _atomic_write_json(path, _encode_record(record)):
            return None
        self._prune()
        return path

    def _prune(self) -> None:
        files = sorted(
            self.games_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
        )
        for path in files[self.limit :]:
            try:
                path.unlink()
            except OSError:
                pass

    def list_records(self, limit: int = 200) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        for path in self.games_dir.glob("*.json"):
            data = self._read_record(path)
            if data is None:
                continue
            data["_path"] = str(path)
            items.append(data)
        items.sort(key=lambda item: item.get("ended_at", ""), reverse=True)
        return items[: max(1, int(limit))]

    def load_record(self, record_id: str) -> Optional[Dict[str, Any]]:
        if not self._safe_id(record_id):
            return None
        path = self.games_dir / f"{record_id}.json"
        if not path.exists():
            return None
        return self._read_record(path)

    def delete_record(self, record_id: str) -> bool:
        if not self._safe_id(record_id):
            return False
        path = self.games_dir / f"{record_id}.json"
        if not path.exists():
            return False
        try:
            path.unlink()
            return True
        except OSError:
            return False

    def clear_records(self) -> int:
        count = 0
        for path in self.games_dir.glob("*.json"):
            try:
                path.unlink()
                count += 1
            except OSError:
                pass
        return count

    @property
    def profile_path(self) -> Path:
        return self.profile.path
