"""机器学习棋力模型与难度 bandit 的单元测试。"""
import tempfile
import unittest
from pathlib import Path

from xiangqi.board import Board
from xiangqi.constants import BLACK, RED
from xiangqi.history import Profile
from xiangqi.learning import (
    RidgeRegressor,
    choose_opening,
    ensure_ml,
    observe_game,
    opening_candidates,
    predict_rating,
    recommend_level,
    skill_features,
)


class RidgeRegressorTest(unittest.TestCase):
    def test_fits_linear_relation(self):
        model = RidgeRegressor(l2=0.0, epochs=900, lr=0.08)
        xs = [[float(i)] for i in range(20)]
        ys = [2.0 * i + 1.0 for i in range(20)]
        model.fit(xs, ys)
        self.assertTrue(model.trained)
        predicted = model.predict([10.0])
        self.assertIsNotNone(predicted)
        self.assertAlmostEqual(float(predicted), 21.0, delta=1.0)

    def test_round_trip(self):
        model = RidgeRegressor()
        model.fit([[1.0, 2.0], [2.0, 3.0], [3.0, 5.0]], [10.0, 14.0, 18.0])
        restored = RidgeRegressor.from_dict(model.to_dict())
        self.assertAlmostEqual(
            model.predict([2.0, 3.0]), restored.predict([2.0, 3.0]), places=6
        )


class RatingModelTest(unittest.TestCase):
    def test_features_are_clamped(self):
        features = skill_features(acpl=5000, accuracy=120, blunder_rate=3, score=2, moves=1)
        self.assertLessEqual(features[0], 900)
        self.assertLessEqual(features[1], 100)
        self.assertEqual(features[2], 1.0)
        self.assertEqual(features[3], 1.0)

    def test_better_play_predicts_higher_rating(self):
        data = {"ml": {}, "games": 10}
        strong = predict_rating(
            data, skill_features(acpl=40, accuracy=95, blunder_rate=0.03, score=0.5)
        )
        weak = predict_rating(
            data, skill_features(acpl=250, accuracy=55, blunder_rate=0.35, score=0.5)
        )
        self.assertGreater(strong, weak + 100)

    def test_recommend_level_tracks_rating(self):
        low = recommend_level({"ml": {}, "games": 10}, 700)
        high = recommend_level({"ml": {}, "games": 10}, 1800)
        self.assertLessEqual(low, 2)
        self.assertGreaterEqual(high, 5)

    def test_observe_game_updates_samples_and_stats(self):
        data = {"ml": {}, "games": 5, "rating": 1000}
        features = skill_features(acpl=90, accuracy=85, blunder_rate=0.05, score=1.0)
        level = observe_game(
            data,
            features,
            score=1.0,
            level=3,
            rating_before=1000,
            opponent_rating=1150,
            opening_key="r:-:b2e2",
        )
        ml = ensure_ml(data)
        self.assertGreaterEqual(len(ml["samples"]), 1)
        self.assertEqual(ml["levels"]["3"], [1.0, 0.0, 0.0])
        self.assertEqual(ml["openings"]["r:-:b2e2"], [1.0, 0.0, 0.0])
        self.assertIn(level, range(1, 7))
        self.assertIsNotNone(ml["last_prediction"])


class OpeningBookTest(unittest.TestCase):
    def test_candidates_by_level_and_side(self):
        self.assertEqual(opening_candidates(RED, [], 3), [])
        candidates = opening_candidates(RED, [], 5)
        self.assertIn("b2e2", candidates)
        black = opening_candidates(BLACK, ["b2e2"], 5)
        self.assertTrue(black)

    def test_choose_opening_is_legal(self):
        board = Board()
        picked = choose_opening({"ml": {}, "games": 0}, RED, [], board, 5)
        self.assertIsNotNone(picked)
        move, key = picked
        self.assertTrue(board.is_legal(move))
        self.assertTrue(key.startswith("r:-:"))

    def test_choose_opening_skips_low_level(self):
        self.assertIsNone(choose_opening({"ml": {}, "games": 0}, RED, [], Board(), 2))


class ProfileLearningTest(unittest.TestCase):
    def test_record_result_persists_learning_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            profile = Profile(path)
            info = profile.record_result(
                opponent_rating=1150,
                score=1.0,
                level=3,
                accuracy=88.0,
                quality_rating=1400,
                acpl=90.0,
                blunders=4,
                moves_count=50,
                opening_key="r:-:b2e2",
            )
            self.assertIn("predicted_rating", info)
            self.assertIn(profile.auto_level(), range(1, 7))
            self.assertIn("AI 学习模型", profile.ml_summary())

            reloaded = Profile(path)
            ml = ensure_ml(reloaded.data)
            self.assertEqual(len(ml["samples"]), 1)
            self.assertTrue(ml["skill_model"])
            self.assertEqual(ml["levels"]["3"], [1.0, 0.0, 0.0])
            self.assertGreaterEqual(reloaded.rating, 400)
            self.assertLessEqual(reloaded.rating, 2400)


if __name__ == "__main__":
    unittest.main()
