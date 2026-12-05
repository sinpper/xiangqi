import json
import tempfile
import unittest
from pathlib import Path

from xiangqi.config import Config
from xiangqi.history import HistoryStore, Profile


class ConfigTest(unittest.TestCase):
    def test_defaults_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config" / "config.json"
            cfg = Config(path)
            self.assertTrue(path.exists())
            self.assertEqual(cfg.get("difficulty"), 3)
            cfg.set("window.width", 1111)
            cfg.set("player_name", "测试")
            self.assertTrue(cfg.save())
            again = Config(path)
            self.assertEqual(again.get("window.width"), 1111)
            self.assertEqual(again.get("player_name"), "测试")

    def test_corrupt_backup(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config.json"
            path.write_text("{bad json", encoding="utf-8")
            cfg = Config(path)
            self.assertEqual(cfg.get("difficulty"), 3)
            backups = list(Path(td).glob("config.broken-*.json"))
            self.assertEqual(len(backups), 1)


class ProfileHistoryTest(unittest.TestCase):
    def test_profile_updates(self):
        with tempfile.TemporaryDirectory() as td:
            profile = Profile(Path(td) / "profile.json")
            self.assertEqual(profile.rating, 1000)
            result = profile.record_result(900, 1.0, 2, accuracy=80.0, quality_rating=1250, acpl=90, blunders=2)
            self.assertGreater(result["delta"], 0)
            self.assertEqual(profile.data["wins"], 1)
            self.assertEqual(profile.data["games"], 1)
            self.assertTrue(Path(td, "profile.json").exists())

    def test_records(self):
        with tempfile.TemporaryDirectory() as td:
            store = HistoryStore(Path(td))
            game = GameStub()
            path = store.save_record(game)
            self.assertIsNotNone(path)
            records = store.list_records()
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["id"], "20260101-120000-abcd")
            self.assertIsNotNone(store.load_record("20260101-120000-abcd"))
            self.assertTrue(store.delete_record("20260101-120000-abcd"))
            self.assertEqual(store.list_records(), [])

    def test_compact_record_is_small_and_roundtrips(self):
        with tempfile.TemporaryDirectory() as td:
            store = HistoryStore(Path(td))
            record = FullRecord()
            pretty = json.dumps(record, ensure_ascii=False, indent=2)
            path = store.save_record(record)
            self.assertIsNotNone(path)
            raw = path.read_text(encoding="utf-8")
            self.assertTrue(raw.startswith('{"f":"xq2"'))
            self.assertNotIn("fen_before", raw)
            self.assertNotIn("\n", raw)
            self.assertLess(len(raw.encode("utf-8")), len(pretty.encode("utf-8")) / 3)

            loaded = store.load_record(record["id"])
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["result"]["winner"], "red")
            self.assertEqual(loaded["result"]["text"], "红方胜 · 绝杀")
            self.assertEqual(loaded["rating_delta"], 18)
            self.assertEqual(loaded["duration_seconds"], 300)
            self.assertEqual([m["uci"] for m in loaded["moves"]], ["b2e2", "h7e7", "b0c2", "h9g7"])
            self.assertEqual(loaded["moves"][1]["side"], "black")

    def test_human_record_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            store = HistoryStore(Path(td))
            record = FullRecord()
            record.update(
                mode="human",
                ai_name="小明",
                ai_level=0,
                auto_mode=False,
                rating_before=None,
                rating_after=None,
                rating_delta=None,
                note="真人对战",
            )
            record["result"] = {"winner": None, "reason": "disconnect", "text": "对局中断 · 对方已离开"}
            path = store.save_record(record)
            self.assertIsNotNone(path)
            raw = path.read_text(encoding="utf-8")
            self.assertIn('"md":"h"', raw)
            self.assertNotIn('"lv"', raw)
            loaded = store.load_record(record["id"])
            self.assertEqual(loaded["mode"], "human")
            self.assertEqual(loaded["ai_name"], "小明")
            self.assertEqual(loaded["result"]["reason"], "disconnect")
            self.assertEqual(loaded["result"]["text"], "对局中断 · 对方已离开")
            self.assertEqual([m["uci"] for m in loaded["moves"]], ["b2e2", "h7e7", "b0c2", "h9g7"])

    def test_legacy_record_is_compacted_on_open(self):
        with tempfile.TemporaryDirectory() as td:
            store = HistoryStore(Path(td))
            old = FullRecord()
            old["moves"][0]["fen_before"] = "x" * 200
            old_path = store.games_dir / "20260101-120000-abcd.json"
            old_path.write_text(json.dumps(old, ensure_ascii=False, indent=2), encoding="utf-8")

            reopened = HistoryStore(Path(td))
            raw = old_path.read_text(encoding="utf-8")
            self.assertTrue(raw.startswith('{"f":"xq2"'))
            self.assertNotIn("fen_before", raw)
            loaded = reopened.load_record("20260101-120000-abcd")
            self.assertEqual(len(loaded["moves"]), 4)
            self.assertEqual(loaded["result"]["reason"], "checkmate")


def GameStub():
    return {
        "format": "xiangqi-record",
        "version": 1,
        "id": "20260101-120000-abcd",
        "started_at": "2026-01-01T12:00:00",
        "ended_at": "2026-01-01T12:05:00",
        "result": {"winner": "red", "reason": "checkmate", "text": "红方胜"},
        "moves": [],
    }


def FullRecord():
    moves = []
    for index, (uci, side) in enumerate(
        [("b2e2", "red"), ("h7e7", "black"), ("b0c2", "red"), ("h9g7", "black")]
    ):
        moves.append(
            {
                "ply": index + 1,
                "side": side,
                "uci": uci,
                "zh": "炮八平五",
                "piece": "炮",
                "captured": None,
                "elapsed_ms": 900,
                "timestamp": "2026-01-01T12:00:00",
                "fen_before": "r" * 120,
                "fen_after": "r" * 120,
            }
        )
    return {
        "format": "xiangqi-record",
        "version": 1,
        "id": "20260101-120000-abcd",
        "started_at": "2026-01-01T12:00:00",
        "ended_at": "2026-01-01T12:05:00",
        "duration_seconds": 300,
        "player_side": "red",
        "player_name": "测试棋手",
        "ai_name": "电脑",
        "ai_level": 3,
        "auto_mode": True,
        "result": {"winner": "red", "reason": "checkmate", "text": "红方胜 · 绝杀"},
        "rating_before": 1000,
        "rating_after": 1018,
        "rating_delta": 18,
        "accuracy": 72.5,
        "acpl": 96.3,
        "blunders": 2,
        "initial_fen": "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w - - 0 1",
        "final_fen": "r" * 120,
        "moves": moves,
        "note": "自动强度",
    }


if __name__ == "__main__":
    unittest.main()
