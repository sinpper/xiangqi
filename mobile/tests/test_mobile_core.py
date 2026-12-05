"""移动端核心回归测试：不依赖 Kivy 图形环境。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from xiangqi.constants import RED, move_from_uci
from xiangqi.game import Game
from xiangqi.history import HistoryStore, Profile


class MobileCoreTests(unittest.TestCase):
    def test_human_game_and_compact_record_roundtrip(self):
        game = Game(player_side=RED, ai_level=0, ai_name="小明", mode="human")
        for uci, by_player in (("b2e2", True), ("h7e7", False), ("b0c2", True)):
            record = game.apply_move(move_from_uci(uci), by_player)
            self.assertIsNotNone(record, uci)

        data = game.build_record(1000, 1000, note="移动端测试")
        self.assertEqual(data["mode"], "human")

        with tempfile.TemporaryDirectory() as tmp:
            store = HistoryStore(tmp)
            path = store.save_record(data)
            self.assertIsNotNone(path)
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("\n", raw)
            self.assertIn('"f":"xq2"', raw)
            self.assertIn('"md":"h"', raw)
            self.assertNotIn("fen_before", raw)

            loaded = store.load_record(data["id"])
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["mode"], "human")
            self.assertEqual([m["uci"] for m in loaded["moves"]], ["b2e2", "h7e7", "b0c2"])

            summary = store.list_records(limit=10)
            self.assertEqual(len(summary), 1)
            self.assertEqual(summary[0]["ai_name"], "小明")

    def test_loss_never_raises_rating(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = Profile(Path(tmp) / "profile.json")
            before = profile.rating
            result = profile.record_result(
                opponent_rating=1400, score=0.0, level=4,
                accuracy=40.0, quality_rating=1000, acpl=180, blunders=12,
                moves_count=50,
            )
            self.assertLessEqual(profile.rating, before)
            self.assertLessEqual(result["delta"], 0)

    def test_win_never_lowers_rating(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = Profile(Path(tmp) / "profile.json")
            before = profile.rating
            result = profile.record_result(
                opponent_rating=700, score=1.0, level=1,
                accuracy=80.0, quality_rating=1000, acpl=60, blunders=2,
                moves_count=40,
            )
            self.assertGreaterEqual(profile.rating, before)
            self.assertGreaterEqual(result["delta"], 0)

    def test_compact_records_stay_small(self):
        game = Game()
        for uci, by_player in (("b2e2", True), ("h7e7", False)):
            game.apply_move(move_from_uci(uci), by_player)
        data = game.build_record(1000, 1000)
        with tempfile.TemporaryDirectory() as tmp:
            store = HistoryStore(tmp)
            path = store.save_record(data)
            self.assertIsNotNone(path)
            self.assertLess(path.stat().st_size, 500)


if __name__ == "__main__":
    unittest.main()
