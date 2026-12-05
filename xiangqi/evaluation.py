"""局面评估：子力 + 位置 + 将帅安全。返回值以红方为正。"""
from __future__ import annotations

from typing import Dict, List

from .board import Board
from .constants import (
    ADVISOR, BLACK, CANNON, ELEPHANT, HORSE, KING, PAWN, PIECE_VALUES, RED,
    ROOK, ROWS,
)

# 红方视角的位置分（行 0 = 黑方底线，行 9 = 红方底线）
_PAWN_CENTER = (0, 0, 8, 14, 14, 8, 0, 0, 0)


def _pawn_bonus(r: int, c: int) -> int:
    if r <= 4:  # 已过河
        return 58 + (4 - r) * 16 + _PAWN_CENTER[c]
    return max(0, 6 - r) * 7 + _PAWN_CENTER[c] // 2


def _horse_bonus(r: int, c: int) -> int:
    center = 15 - abs(c - 4) * 3 - abs(r - 5) * 2
    advance = max(0, 6 - r) * 3 if r < 7 else 0
    return center + advance


def _cannon_bonus(r: int, c: int) -> int:
    center = 10 - abs(c - 4) * 2
    advance = max(0, 6 - r) * 2 if r < 7 else 0
    return center + advance


def _rook_bonus(r: int, c: int) -> int:
    return 7 - abs(c - 4) * 2 + max(0, 6 - r) * 2


def _advisor_bonus(r: int, c: int) -> int:
    # 士留在九宫中心附近略有加成
    return 6 if c == 4 else 2


def _elephant_bonus(r: int, c: int) -> int:
    return 5 if (r, c) in ((9, 2), (9, 6), (7, 0), (7, 4), (7, 8)) else 2


_BONUS = {
    PAWN: _pawn_bonus,
    HORSE: _horse_bonus,
    CANNON: _cannon_bonus,
    ROOK: _rook_bonus,
    ADVISOR: _advisor_bonus,
    ELEPHANT: _elephant_bonus,
    KING: lambda r, c: 0,
}


def _king_safety(board: Board, side: int) -> int:
    sign = 1 if side == RED else -1
    king = board.king_sq(side)
    if king < 0:
        return -10000
    kr, kc = divmod(king, 9)
    score = 0
    advisors = 0
    elephants = 0
    for p in board.squares:
        if p == sign * ADVISOR:
            advisors += 1
        elif p == sign * ELEPHANT:
            elephants += 1
    score -= (2 - advisors) * 24
    score -= (2 - elephants) * 15
    # 将帅离开底线会被惩罚，但残局允许御驾亲征，因此惩罚较轻
    if side == RED:
        score -= max(0, 9 - kr) * 7
    else:
        score -= max(0, kr) * 7
    # 中线无子保护时略作惩罚
    if kc == 4:
        score -= 3
    return score


def evaluate(board: Board) -> int:
    score = 0
    for index, piece in enumerate(board.squares):
        if piece == 0:
            continue
        kind = piece if piece > 0 else -piece
        side = RED if piece > 0 else BLACK
        r, c = divmod(index, 9)
        value = PIECE_VALUES[kind]
        if side == RED:
            value += _BONUS[kind](r, c)
            score += value
        else:
            value += _BONUS[kind](ROWS - 1 - r, c)
            score -= value
    score += _king_safety(board, RED) - _king_safety(board, BLACK)
    # 行棋方微弱先手
    score += 5 if board.side == RED else -5
    return score


def evaluate_for_side(board: Board, side: int) -> int:
    score = evaluate(board)
    return score if side == RED else -score
