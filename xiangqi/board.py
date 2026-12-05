"""象棋棋盘表示、走法生成与规则判定。

坐标约定：row 0 在黑方底线，row 9 在红方底线；col 0 在画面左侧。
红方棋子为正数，黑方棋子为负数，绝对值对应兵种。
"""
from __future__ import annotations

import random
from typing import List, Optional, Sequence, Tuple

from .constants import (
    ADVISOR, ADVISOR_ATTACKERS, ADVISOR_TARGETS, BLACK, CANNON, CELLS, COLS,
    ELEPHANT, ELEPHANT_ATTACKERS, ELEPHANT_SIDE, ELEPHANT_TARGETS, EMPTY,
    FEN_TO_PIECE, HORSE, HORSE_ATTACKERS, HORSE_TARGETS, KING, KING_TARGETS,
    PALACE, PAWN, PIECE_TO_FEN, PIECE_VALUES, RAYS, RED, ROOK, ROWS,
    START_FEN, inside, rc, sq, uci_from_move,
)

Move = Tuple[int, int]
Undo = Tuple[int, int, int, int]  # captured, halfmove, fullmove, hash

_rng = random.Random(0x5EEDC0DE)
ZOBRIST_PIECE = {p: [_rng.getrandbits(64) for _ in range(CELLS)] for p in range(-7, 8) if p != 0}
ZOBRIST_SIDE = _rng.getrandbits(64)


class Board:
    __slots__ = ("squares", "side", "halfmove", "fullmove", "hash")

    def __init__(self, fen: Optional[str] = None):
        self.squares: List[int] = [EMPTY] * CELLS
        self.side: int = RED
        self.halfmove: int = 0
        self.fullmove: int = 1
        self.hash: int = 0
        self.set_fen(fen or START_FEN)

    # ------------------------------------------------------------------
    # FEN
    # ------------------------------------------------------------------
    def set_fen(self, fen: str) -> None:
        parts = fen.strip().split()
        if len(parts) < 2:
            raise ValueError("FEN 至少需要棋盘和行棋方两部分")
        ranks = parts[0].split("/")
        if len(ranks) != ROWS:
            raise ValueError(f"FEN 应有 {ROWS} 行，实际 {len(ranks)} 行")
        board = [EMPTY] * CELLS
        for r, rank in enumerate(ranks):
            c = 0
            for ch in rank:
                if ch.isdigit():
                    c += int(ch)
                else:
                    if ch not in FEN_TO_PIECE:
                        raise ValueError(f"未知 FEN 棋子: {ch!r}")
                    if c >= COLS:
                        raise ValueError("FEN 某行超过 9 列")
                    board[sq(r, c)] = FEN_TO_PIECE[ch]
                    c += 1
            if c != COLS:
                raise ValueError(f"FEN 第 {r + 1} 行不是 9 列")
        self.squares = board
        self.side = RED if parts[1].lower().startswith("w") or parts[1] == "r" else BLACK
        self.halfmove = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else 0
        self.fullmove = int(parts[5]) if len(parts) > 5 and parts[5].isdigit() else 1
        self.hash = self._compute_hash()

    def _compute_hash(self) -> int:
        h = 0
        for i, p in enumerate(self.squares):
            if p:
                h ^= ZOBRIST_PIECE[p][i]
        if self.side == BLACK:
            h ^= ZOBRIST_SIDE
        return h

    def to_fen(self) -> str:
        ranks = []
        for r in range(ROWS):
            row = []
            empty = 0
            for c in range(COLS):
                p = self.squares[sq(r, c)]
                if p == EMPTY:
                    empty += 1
                else:
                    if empty:
                        row.append(str(empty))
                        empty = 0
                    row.append(PIECE_TO_FEN[p])
            if empty:
                row.append(str(empty))
            ranks.append("".join(row))
        side = "w" if self.side == RED else "b"
        return f"{'/'.join(ranks)} {side} - - {self.halfmove} {self.fullmove}"

    # ------------------------------------------------------------------
    # 基本访问
    # ------------------------------------------------------------------
    def piece_at(self, row: int, col: int) -> int:
        if not inside(row, col):
            return EMPTY
        return self.squares[sq(row, col)]

    def king_sq(self, side: int) -> int:
        target = KING if side == RED else -KING
        if side == RED:
            rows = range(7, 10)
        else:
            rows = range(0, 3)
        for r in rows:
            base = r * COLS
            for c in range(3, 6):
                if self.squares[base + c] == target:
                    return base + c
        return -1

    def in_check(self, side: Optional[int] = None) -> bool:
        side = self.side if side is None else side
        k = self.king_sq(side)
        if k < 0:
            return False
        return self.is_attacked(k, BLACK if side == RED else RED)

    # ------------------------------------------------------------------
    # 受攻击判定（供将军、飞将、合法着法使用）
    # ------------------------------------------------------------------
    def is_attacked(self, target: int, by_side: int) -> bool:
        if target < 0:
            return False
        b = self.squares
        r, c = rc(target)
        sign = 1 if by_side == RED else -1

        # 兵/卒
        if by_side == RED:
            if r + 1 < ROWS and b[sq(r + 1, c)] == PAWN:
                return True
            if r <= 4:
                if c > 0 and b[sq(r, c - 1)] == PAWN:
                    return True
                if c < COLS - 1 and b[sq(r, c + 1)] == PAWN:
                    return True
        else:
            if r - 1 >= 0 and b[sq(r - 1, c)] == -PAWN:
                return True
            if r >= 5:
                if c > 0 and b[sq(r, c - 1)] == -PAWN:
                    return True
                if c < COLS - 1 and b[sq(r, c + 1)] == -PAWN:
                    return True

        # 士
        for frm in ADVISOR_ATTACKERS[target]:
            if b[frm] == sign * ADVISOR:
                return True

        # 象
        for frm, eye in ELEPHANT_ATTACKERS[target]:
            if b[frm] == sign * ELEPHANT and b[eye] == EMPTY:
                return True

        # 马
        for frm, leg in HORSE_ATTACKERS[target]:
            if b[frm] == sign * HORSE and b[leg] == EMPTY:
                return True

        # 王（贴身）
        for n in (target - COLS, target + COLS, target - 1, target + 1):
            if 0 <= n < CELLS and abs((n % COLS) - c) <= 1 and b[n] == sign * KING:
                return True

        # 车 / 炮 / 飞将：沿四条直线扫描
        for direction, ray in enumerate(RAYS[target]):
            first = 0
            for distance, n in enumerate(ray, 1):
                p = b[n]
                if p == EMPTY:
                    continue
                if first == 0:
                    k = abs(p)
                    if p * sign > 0:
                        if k == ROOK:
                            return True
                        # 车/炮方向：竖线任意距离飞将；横线仅贴身王
                        if k == KING and (direction < 2 or distance == 1):
                            return True
                    first = p
                    continue
                if p * sign > 0 and abs(p) == CANNON:
                    return True
                break

        return False

    # ------------------------------------------------------------------
    # 伪合法着法
    # ------------------------------------------------------------------
    def pseudo_moves(self, captures_only: bool = False) -> List[Move]:
        side = self.side
        sign = 1 if side == RED else -1
        b = self.squares
        moves: List[Move] = []
        add = moves.append

        for frm, piece in enumerate(b):
            if piece == EMPTY or piece * sign <= 0:
                continue
            kind = piece if piece > 0 else -piece
            r, c = divmod(frm, COLS)

            if kind == PAWN:
                forward = -1 if side == RED else 1
                nr = r + forward
                if 0 <= nr < ROWS:
                    to = nr * COLS + c
                    if not captures_only or (b[to] != 0 and b[to] * sign < 0):
                        add((frm, to))
                crossed = r <= 4 if side == RED else r >= 5
                if crossed:
                    if c > 0:
                        to = frm - 1
                        if not captures_only or (b[to] != 0 and b[to] * sign < 0):
                            add((frm, to))
                    if c < COLS - 1:
                        to = frm + 1
                        if not captures_only or (b[to] != 0 and b[to] * sign < 0):
                            add((frm, to))

            elif kind == HORSE:
                for to, leg in HORSE_TARGETS[frm]:
                    if b[leg] != EMPTY:
                        continue
                    target = b[to]
                    if target == EMPTY:
                        if not captures_only:
                            add((frm, to))
                    elif target * sign < 0:
                        add((frm, to))

            elif kind == ELEPHANT:
                allowed = ELEPHANT_SIDE[side]
                for to, eye in ELEPHANT_TARGETS[frm]:
                    if to not in allowed or b[eye] != EMPTY:
                        continue
                    target = b[to]
                    if target == EMPTY:
                        if not captures_only:
                            add((frm, to))
                    elif target * sign < 0:
                        add((frm, to))

            elif kind == ADVISOR:
                for to in ADVISOR_TARGETS[frm]:
                    target = b[to]
                    if target == EMPTY:
                        if not captures_only:
                            add((frm, to))
                    elif target * sign < 0:
                        add((frm, to))

            elif kind == KING:
                for to in KING_TARGETS[frm]:
                    target = b[to]
                    if target == EMPTY:
                        if not captures_only:
                            add((frm, to))
                    elif target * sign < 0:
                        add((frm, to))

            elif kind == ROOK:
                for ray in RAYS[frm]:
                    for to in ray:
                        target = b[to]
                        if target == EMPTY:
                            if not captures_only:
                                add((frm, to))
                        else:
                            if target * sign < 0:
                                add((frm, to))
                            break

            elif kind == CANNON:
                for ray in RAYS[frm]:
                    screened = False
                    for to in ray:
                        target = b[to]
                        if not screened:
                            if target == EMPTY:
                                if not captures_only:
                                    add((frm, to))
                            else:
                                screened = True
                        else:
                            if target != EMPTY:
                                if target * sign < 0:
                                    add((frm, to))
                                break

        return moves

    # ------------------------------------------------------------------
    # 合法着法
    # ------------------------------------------------------------------
    def legal_moves(self, captures_only: bool = False) -> List[Move]:
        side = self.side
        legal: List[Move] = []
        for move in self.pseudo_moves(captures_only):
            undo = self.make_move(move)
            if not self.in_check(side):
                legal.append(move)
            self.unmake_move(move, undo)
        return legal

    def is_legal(self, move: Move) -> bool:
        frm, to = move
        if not (0 <= frm < CELLS and 0 <= to < CELLS) or self.squares[frm] == EMPTY:
            return False
        if move not in self.pseudo_moves():
            return False
        side = self.side
        undo = self.make_move(move)
        ok = not self.in_check(side)
        self.unmake_move(move, undo)
        return ok

    def has_legal_moves(self) -> bool:
        side = self.side
        for move in self.pseudo_moves():
            undo = self.make_move(move)
            ok = not self.in_check(side)
            self.unmake_move(move, undo)
            if ok:
                return True
        return False

    # ------------------------------------------------------------------
    # 走子 / 悔子
    # ------------------------------------------------------------------
    def make_move(self, move: Move) -> Undo:
        frm, to = move
        b = self.squares
        piece = b[frm]
        if piece == EMPTY:
            raise ValueError(f"起点无棋子: {move}")
        captured = b[to]
        undo: Undo = (captured, self.halfmove, self.fullmove, self.hash)

        h = self.hash
        h ^= ZOBRIST_PIECE[piece][frm]
        h ^= ZOBRIST_PIECE[piece][to]
        if captured:
            h ^= ZOBRIST_PIECE[captured][to]
        h ^= ZOBRIST_SIDE

        b[frm] = EMPTY
        b[to] = piece
        self.halfmove = 0 if (captured or abs(piece) == PAWN) else self.halfmove + 1
        if self.side == BLACK:
            self.fullmove += 1
        self.side ^= 1
        self.hash = h
        return undo

    def unmake_move(self, move: Move, undo: Undo) -> None:
        frm, to = move
        captured, halfmove, fullmove, old_hash = undo
        b = self.squares
        b[frm] = b[to]
        b[to] = captured
        self.side ^= 1
        self.halfmove = halfmove
        self.fullmove = fullmove
        self.hash = old_hash

    def make_null(self) -> int:
        old = self.hash
        self.side ^= 1
        self.hash ^= ZOBRIST_SIDE
        return old

    def unmake_null(self, old_hash: int) -> None:
        self.side ^= 1
        self.hash = old_hash

    # ------------------------------------------------------------------
    # 复制与调试
    # ------------------------------------------------------------------
    def copy(self) -> "Board":
        other = Board.__new__(Board)
        other.squares = self.squares.copy()
        other.side = self.side
        other.halfmove = self.halfmove
        other.fullmove = self.fullmove
        other.hash = self.hash
        return other

    def result(self) -> Optional[int]:
        """返回胜方；若尚未结束返回 None。无子可走（困毙）同样判负。"""
        if not self.has_legal_moves():
            return BLACK if self.side == RED else RED
        return None

    def perft(self, depth: int) -> int:
        if depth <= 0:
            return 1
        total = 0
        side = self.side
        for move in self.pseudo_moves():
            undo = self.make_move(move)
            if not self.in_check(side):
                total += self.perft(depth - 1)
            self.unmake_move(move, undo)
        return total

    def __str__(self) -> str:
        names = {
            1: "帅", 2: "仕", 3: "相", 4: "马", 5: "车", 6: "炮", 7: "兵",
            -1: "将", -2: "士", -3: "象", -4: "马", -5: "车", -6: "炮", -7: "卒",
        }
        lines = []
        for r in range(ROWS):
            row = []
            for c in range(COLS):
                p = self.squares[sq(r, c)]
                row.append(names.get(p, "·"))
            lines.append(" ".join(row))
        lines.append(f"side={'red' if self.side == RED else 'black'} halfmove={self.halfmove}")
        return "\n".join(lines)
