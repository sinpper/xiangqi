import unittest

from xiangqi.board import Board
from xiangqi.constants import BLACK, RED, move_from_uci, sq


class BoardRulesTest(unittest.TestCase):
    def test_initial_perft(self):
        board = Board()
        self.assertEqual(board.perft(1), 44)
        self.assertEqual(board.perft(2), 1920)

    def test_flying_general_blocks_exposing_move(self):
        board = Board("4k4/9/9/9/9/4R4/9/9/9/4K4 w - - 0 1")
        rook = sq(5, 4)
        self.assertFalse(board.is_legal((rook, sq(5, 0))))
        self.assertTrue(board.is_legal((rook, sq(4, 4))))

    def test_horse_leg(self):
        board = Board("4k4/9/9/9/4P4/4N4/9/9/9/4K4 w - - 0 1")
        horse = sq(5, 4)
        target = sq(3, 3)
        self.assertFalse(board.is_legal((horse, target)))
        self.assertTrue(board.is_legal((horse, sq(7, 3))))

    def test_elephant_eye(self):
        board = Board("3k5/9/9/9/9/9/9/9/1P7/2B1K4 w - - 0 1")
        elephant = sq(9, 2)
        self.assertFalse(board.is_legal((elephant, sq(7, 0))))
        board = Board("3k5/9/9/9/9/9/9/9/9/2B1K4 w - - 0 1")
        self.assertTrue(board.is_legal((elephant, sq(7, 0))))

    def test_cannon_screen(self):
        board = Board("4k4/9/9/4p4/9/4r4/9/4C4/9/4K4 w - - 0 1")
        cannon = sq(7, 4)
        moves = board.pseudo_moves()
        self.assertNotIn((cannon, sq(0, 4)), moves)
        board = Board("4k4/9/9/9/9/4r4/9/4C4/9/4K4 w - - 0 1")
        self.assertIn((cannon, sq(0, 4)), board.pseudo_moves())

    def test_checkmate_position(self):
        board = Board("R3k4/4R4/9/9/9/9/9/9/9/4K4 b - - 0 1")
        self.assertTrue(board.in_check())
        self.assertFalse(board.has_legal_moves())
        self.assertEqual(board.result(), RED)

    def test_fen_roundtrip(self):
        board = Board()
        self.assertEqual(Board(board.to_fen()).to_fen(), board.to_fen())
        move = move_from_uci("h2e2")
        self.assertTrue(board.is_legal(move))


if __name__ == "__main__":
    unittest.main()
