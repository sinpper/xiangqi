"""中文棋谱记谱法。"""
from __future__ import annotations

from typing import List

from .board import Board, Move
from .constants import (
    ADVISOR, BLACK, CANNON, ELEPHANT, HORSE, KING, PAWN, PIECE_NAMES, RED,
    ROOK, rc,
)

_CN_NUM = "一二三四五六七八九"
_FRONT_LABELS = {
    2: ("前", "后"),
    3: ("前", "中", "后"),
    4: ("前", "二", "三", "后"),
    5: ("一", "二", "三", "四", "五"),
}


def _file_char(side: int, col: int) -> str:
    """红方从右向左一至九；黑方从左向右 1 至 9。"""
    if side == RED:
        return _CN_NUM[8 - col]
    return str(col + 1)


def _num_char(side: int, value: int) -> str:
    if side == RED:
        return _CN_NUM[value - 1]
    return str(value)


def _front_label(side: int, rows: List[int], row: int) -> str:
    # 红方行号小的一侧为“前”，黑方行号大的一侧为“前”
    ordered = sorted(rows, reverse=(side == BLACK))
    idx = ordered.index(row)
    labels = _FRONT_LABELS.get(len(ordered))
    if labels:
        return labels[idx]
    return _CN_NUM[idx] if idx < 9 else str(idx + 1)


def move_to_chinese(board: Board, move: Move) -> str:
    frm, to = move
    piece = board.squares[frm]
    if piece == 0:
        return ""
    side = RED if piece > 0 else BLACK
    kind = abs(piece)
    r1, c1 = rc(frm)
    r2, c2 = rc(to)
    name = PIECE_NAMES[side][kind]

    # 同一纵线上有多个同种子力时，使用前/后等前缀
    same: List[int] = []
    for r in range(10):
        if board.squares[r * 9 + c1] == piece:
            same.append(r)
    lead = ""
    if len(same) > 1:
        lead = _front_label(side, same, r1) + name
    else:
        lead = name + _file_char(side, c1)

    if r1 == r2:
        return lead + "平" + _file_char(side, c2)

    forward = (r2 < r1) if side == RED else (r2 > r1)
    action = "进" if forward else "退"
    if kind in (HORSE, ELEPHANT, ADVISOR):
        target = _file_char(side, c2)
    else:
        target = _num_char(side, abs(r2 - r1))
    return lead + action + target
