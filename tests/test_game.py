import unittest

from xiangqi.board import Board
from xiangqi.constants import RED, move_from_uci, sq
from xiangqi.game import Game
from xiangqi.notation import move_to_chinese


class NotationTest(unittest.TestCase):
    def test_red_openings(self):
        board = Board()
        self.assertEqual(move_to_chinese(board, move_from_uci("h2e2")), "炮二平五")
        self.assertEqual(move_to_chinese(board, move_from_uci("h0g2")), "马二进三")
        self.assertEqual(move_to_chinese(board, move_from_uci("a3a4")), "兵九进一")

    def test_black_opening(self):
        board = Board()
        board.make_move(move_from_uci("h2e2"))
        self.assertEqual(move_to_chinese(board, move_from_uci("h7e7")), "炮8平5")

    def test_same_file_disambiguation(self):
        board = Board("3k5/9/9/9/9/9/9/9/R8/R3K4 w - - 0 1")
        move = (sq(8, 0), sq(7, 0))
        self.assertEqual(move_to_chinese(board, move), "前车进一")


class GameTest(unittest.TestCase):
    def test_checkmate_and_record(self):
        game = Game(initial_fen="4k4/1R7/9/9/4P4/9/9/9/R8/4K4 w - - 0 1")
        record = game.apply_move((sq(8, 0), sq(0, 0)), by_player=True)
        self.assertIsNotNone(record)
        self.assertIsNotNone(game.result)
        self.assertEqual(game.result.winner, RED)
        self.assertEqual(game.result.reason, "checkmate")
        self.assertEqual(record.zh, "车九进八")

    def test_undo_restores_turn_and_result(self):
        game = Game()
        game.apply_move(move_from_uci("h2e2"), by_player=True)
        game.apply_move(move_from_uci("h7e7"), by_player=False)
        self.assertEqual(game.board.side, RED)
        self.assertEqual(game.undo_for_player(), 2)
        self.assertEqual(game.move_count, 0)
        self.assertEqual(game.board.to_fen(), Board().to_fen())
        self.assertIsNone(game.result)
        self.assertTrue(game.player_turn)

    def test_repetition_is_draw(self):
        # 双方王/车来回，形成三次重复局面
        game = Game(initial_fen="3k5/9/9/9/9/9/9/9/R8/4K4 w - - 0 1")
        moves = [
            ("a1a2", True), ("d9d8", False),
            ("a2a1", True), ("d8d9", False),
            ("a1a2", True), ("d9d8", False),
            ("a2a1", True), ("d8d9", False),
        ]
        for uci, player in moves:
            record = game.apply_move(move_from_uci(uci), by_player=player)
            self.assertIsNotNone(record, uci)
        self.assertIsNotNone(game.result)
        self.assertEqual(game.result.reason, "repetition")

    def test_resign(self):
        game = Game()
        game.resign()
        self.assertEqual(game.result.reason, "resign")
        self.assertEqual(game.result.winner, 1)


if __name__ == "__main__":
    unittest.main()
