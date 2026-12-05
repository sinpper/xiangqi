"""中国象棋基础常量与几何预计算。"""
from __future__ import annotations

from typing import Dict, List, Tuple

# ---------------------------------------------------------------------------
# 棋盘与棋子
# ---------------------------------------------------------------------------
ROWS = 10
COLS = 9
CELLS = ROWS * COLS

RED = 0
BLACK = 1

EMPTY = 0
KING = 1
ADVISOR = 2
ELEPHANT = 3
HORSE = 4
ROOK = 5
CANNON = 6
PAWN = 7

PIECE_KINDS = (KING, ADVISOR, ELEPHANT, HORSE, ROOK, CANNON, PAWN)

PIECE_NAMES = {
    RED: {KING: "帅", ADVISOR: "仕", ELEPHANT: "相", HORSE: "马", ROOK: "车", CANNON: "炮", PAWN: "兵"},
    BLACK: {KING: "将", ADVISOR: "士", ELEPHANT: "象", HORSE: "马", ROOK: "车", CANNON: "炮", PAWN: "卒"},
}
SIDE_NAMES = {RED: "红方", BLACK: "黑方"}

# FEN 中的棋子字母（大写红方 / 小写黑方）
FEN_TO_PIECE = {
    "K": KING, "A": ADVISOR, "B": ELEPHANT, "E": ELEPHANT, "N": HORSE,
    "H": HORSE, "R": ROOK, "C": CANNON, "P": PAWN,
    "k": -KING, "a": -ADVISOR, "b": -ELEPHANT, "e": -ELEPHANT, "n": -HORSE,
    "h": -HORSE, "r": -ROOK, "c": -CANNON, "p": -PAWN,
}
PIECE_TO_FEN = {
    1: "K", 2: "A", 3: "B", 4: "N", 5: "R", 6: "C", 7: "P",
    -1: "k", -2: "a", -3: "b", -4: "n", -5: "r", -6: "c", -7: "p",
}

START_FEN = "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w - - 0 1"

# 子力价值（厘兵）
PIECE_VALUES = {
    KING: 0,
    ADVISOR: 200,
    ELEPHANT: 200,
    HORSE: 400,
    ROOK: 900,
    CANNON: 450,
    PAWN: 100,
}

DIFFICULTY_LABELS = {
    1: "入门",
    2: "初级",
    3: "中级",
    4: "高级",
    5: "大师",
    6: "特级大师",
}


def sq(row: int, col: int) -> int:
    return row * COLS + col


def rc(index: int) -> Tuple[int, int]:
    return divmod(index, COLS)


def inside(row: int, col: int) -> bool:
    return 0 <= row < ROWS and 0 <= col < COLS


def side_of(piece: int) -> int:
    return RED if piece > 0 else BLACK


def enemy(side: int) -> int:
    return BLACK if side == RED else RED


def piece_sign(side: int) -> int:
    return 1 if side == RED else -1


def is_red_piece(piece: int) -> bool:
    return piece > 0


def kind_of(piece: int) -> int:
    return abs(piece)


def uci_from_move(frm: int, to: int) -> str:
    """a0-i9 坐标记法，左下角为 a0。"""
    fr, fc = rc(frm)
    tr, tc = rc(to)
    return f"{chr(97 + fc)}{9 - fr}{chr(97 + tc)}{9 - tr}"


def move_from_uci(text: str) -> Tuple[int, int]:
    text = text.strip().lower()
    if len(text) != 4:
        raise ValueError(f"非法坐标着法: {text!r}")
    fc = ord(text[0]) - 97
    fr = 9 - int(text[1])
    tc = ord(text[2]) - 97
    tr = 9 - int(text[3])
    if not (inside(fr, fc) and inside(tr, tc)):
        raise ValueError(f"坐标越界: {text!r}")
    return sq(fr, fc), sq(tr, tc)


# ---------------------------------------------------------------------------
# 九宫、象眼、马腿等几何
# ---------------------------------------------------------------------------
PALACE = {
    RED: {sq(r, c) for r in range(7, 10) for c in range(3, 6)},
    BLACK: {sq(r, c) for r in range(0, 3) for c in range(3, 6)},
}
ELEPHANT_SIDE = {
    RED: {sq(r, c) for r in range(5, 10) for c in range(COLS)},
    BLACK: {sq(r, c) for r in range(0, 5) for c in range(COLS)},
}

RAY_DIRS: List[Tuple[int, int]] = [(-1, 0), (1, 0), (0, -1), (0, 1)]

RAYS: List[List[List[int]]] = [[[] for _ in range(len(RAY_DIRS))] for _ in range(CELLS)]
for _r in range(ROWS):
    for _c in range(COLS):
        _frm = sq(_r, _c)
        for _di, (_dr, _dc) in enumerate(RAY_DIRS):
            _rr, _cc = _r + _dr, _c + _dc
            while inside(_rr, _cc):
                RAYS[_frm][_di].append(sq(_rr, _cc))
                _rr += _dr
                _cc += _dc

HORSE_TARGETS: List[List[Tuple[int, int]]] = [[] for _ in range(CELLS)]
HORSE_ATTACKERS: List[List[Tuple[int, int]]] = [[] for _ in range(CELLS)]
_HORSE_DELTAS = [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]
for _r in range(ROWS):
    for _c in range(COLS):
        _frm = sq(_r, _c)
        for _dr, _dc in _HORSE_DELTAS:
            _tr, _tc = _r + _dr, _c + _dc
            if not inside(_tr, _tc):
                continue
            _lr = _r + (_dr // 2 if abs(_dr) == 2 else 0)
            _lc = _c + (_dc // 2 if abs(_dc) == 2 else 0)
            _target = sq(_tr, _tc)
            _leg = sq(_lr, _lc)
            HORSE_TARGETS[_frm].append((_target, _leg))
            HORSE_ATTACKERS[_target].append((_frm, _leg))

ELEPHANT_TARGETS: List[List[Tuple[int, int]]] = [[] for _ in range(CELLS)]
ELEPHANT_ATTACKERS: List[List[Tuple[int, int]]] = [[] for _ in range(CELLS)]
for _r in range(ROWS):
    for _c in range(COLS):
        _frm = sq(_r, _c)
        for _dr, _dc in ((-2, -2), (-2, 2), (2, -2), (2, 2)):
            _tr, _tc = _r + _dr, _c + _dc
            if not inside(_tr, _tc):
                continue
            _eye = sq(_r + _dr // 2, _c + _dc // 2)
            _target = sq(_tr, _tc)
            ELEPHANT_TARGETS[_frm].append((_target, _eye))
            ELEPHANT_ATTACKERS[_target].append((_frm, _eye))

ADVISOR_TARGETS: List[List[int]] = [[] for _ in range(CELLS)]
ADVISOR_ATTACKERS: List[List[int]] = [[] for _ in range(CELLS)]
for _side, _palace in PALACE.items():
    for _frm in _palace:
        _r, _c = rc(_frm)
        for _dr, _dc in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            _target = sq(_r + _dr, _c + _dc)
            if _target in _palace:
                ADVISOR_TARGETS[_frm].append(_target)
                ADVISOR_ATTACKERS[_target].append(_frm)

KING_TARGETS: List[List[int]] = [[] for _ in range(CELLS)]
for _side, _palace in PALACE.items():
    for _frm in _palace:
        _r, _c = rc(_frm)
        for _dr, _dc in RAY_DIRS:
            _target = sq(_r + _dr, _c + _dc)
            if _target in _palace:
                KING_TARGETS[_frm].append(_target)

FRIENDLY_NAME = {
    KING: "将帅", ADVISOR: "士仕", ELEPHANT: "象相", HORSE: "马",
    ROOK: "车", CANNON: "炮", PAWN: "兵卒",
}
