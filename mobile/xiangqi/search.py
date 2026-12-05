"""Alpha-Beta 搜索引擎。

为纯 Python 实现，使用迭代加深、置换表、杀手着法、历史启发、
静态搜索与根节点难度扰动。默认搜索线程由 UI 的 QThread 承载。
"""
from __future__ import annotations

import random
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .board import Board, Move
from .constants import PAWN, PIECE_VALUES
from .evaluation import evaluate_for_side

MATE = 1_000_000
MATE_BOUND = 900_000
INF = 2_000_000

# 置换表标志
TT_EXACT = 0
TT_LOWER = 1
TT_UPPER = 2


class SearchCancelled(Exception):
    """外部取消（例如悔棋或退出）。"""


class _TimeUp(Exception):
    pass


@dataclass(frozen=True)
class SearchLimits:
    max_depth: int = 4
    time_ms: int = 1200
    noise_cp: int = 0
    blunder_rate: float = 0.0
    full_root: bool = False


@dataclass
class SearchResult:
    move: Optional[Move] = None
    score: int = 0
    depth: int = 0
    nodes: int = 0
    elapsed_ms: int = 0
    scores: Dict[Move, int] = field(default_factory=dict)
    mate_in: Optional[int] = None


class XiangqiEngine:
    def __init__(self) -> None:
        self.tt: Dict[int, Tuple[int, int, int, Optional[Move]]] = {}
        self.killers: List[List[Optional[Move]]] = [[None, None] for _ in range(64)]
        self.history: Dict[Tuple[int, int, int], int] = defaultdict(int)
        self.nodes = 0
        self._deadline: Optional[float] = None
        self._stop = False
        self._tt_limit = 240_000
        self._rng = random.Random()

    # ------------------------------------------------------------------
    # 外部控制
    # ------------------------------------------------------------------
    def cancel(self) -> None:
        self._stop = True

    def clear(self) -> None:
        self.tt.clear()
        self.history.clear()
        self.killers = [[None, None] for _ in range(64)]

    # ------------------------------------------------------------------
    # 入口
    # ------------------------------------------------------------------
    def search(self, board: Board, limits: SearchLimits) -> SearchResult:
        self._stop = False
        self.nodes = 0
        started = time.perf_counter()
        self._deadline = started + max(0.05, limits.time_ms / 1000.0)
        for k in self.killers:
            k[0] = k[1] = None
        if len(self.tt) > self._tt_limit:
            self.tt.clear()

        snapshot = (board.squares.copy(), board.side, board.halfmove, board.fullmove, board.hash)
        legal = board.legal_moves()
        if not legal:
            return SearchResult(nodes=0, elapsed_ms=0)
        fallback = legal[0]
        best_result = SearchResult(move=fallback, score=0, depth=0, scores={})
        completed_scores: Dict[Move, int] = {}
        try:
            for depth in range(1, max(1, limits.max_depth) + 1):
                try:
                    move, score, scores = self._root_search(board, depth, limits)
                except _TimeUp:
                    break
                best_result = SearchResult(
                    move=move,
                    score=score,
                    depth=depth,
                    nodes=self.nodes,
                    elapsed_ms=int((time.perf_counter() - started) * 1000),
                    scores=scores,
                )
                completed_scores = scores
                if abs(score) >= MATE_BOUND:
                    break
                elapsed = time.perf_counter() - started
                if elapsed * 1000 > limits.time_ms * 0.68 and depth >= 2:
                    break
        except SearchCancelled:
            self._restore(board, snapshot)
            raise
        except Exception:
            self._restore(board, snapshot)
            raise

        # 正常结束时确保棋盘回到初始状态
        self._restore(board, snapshot)
        if completed_scores:
            chosen = self._choose_move(completed_scores, limits, fallback)
            best_result.move = chosen
            best_result.scores = completed_scores
            best_result.depth = max(best_result.depth, 1)
            best_result.nodes = self.nodes
            best_result.elapsed_ms = int((time.perf_counter() - started) * 1000)
            best_result.score = completed_scores.get(chosen, best_result.score)
            if best_result.score > MATE_BOUND:
                plies = MATE - best_result.score
                best_result.mate_in = max(1, (plies + 1) // 2)
        return best_result

    @staticmethod
    def _restore(board: Board, snapshot) -> None:
        squares, side, halfmove, fullmove, h = snapshot
        board.squares = squares
        board.side = side
        board.halfmove = halfmove
        board.fullmove = fullmove
        board.hash = h

    # ------------------------------------------------------------------
    # 根节点
    # ------------------------------------------------------------------
    def _root_search(self, board: Board, depth: int, limits: SearchLimits):
        side = board.side
        tt_move = None
        entry = self.tt.get(board.hash)
        if entry:
            tt_move = entry[3]
        moves = board.legal_moves()
        ordered = self._order_moves(board, moves, tt_move, 0)
        alpha = -INF
        beta = INF
        best_score = -INF
        best_move = ordered[0]
        scores: Dict[Move, int] = {}
        full = limits.full_root or limits.noise_cp > 0 or limits.blunder_rate > 0

        for move in ordered:
            self._check_abort()
            undo = board.make_move(move)
            try:
                if full:
                    score = -self._negamax(board, depth - 1, -INF, INF, 1)
                else:
                    score = -self._negamax(board, depth - 1, -beta, -alpha, 1)
            finally:
                board.unmake_move(move, undo)
            scores[move] = score
            if score > best_score:
                best_score = score
                best_move = move
            if score > alpha:
                alpha = score

        self.tt[board.hash] = (
            depth, self._to_tt(best_score, 0), TT_EXACT, best_move,
        )
        return best_move, best_score, scores

    def _choose_move(self, scores: Dict[Move, int], limits: SearchLimits, fallback: Move) -> Move:
        if not scores:
            return fallback
        best_move = max(scores, key=scores.get)
        best_score = scores[best_move]
        if best_score >= MATE_BOUND:
            return best_move
        # 初学者偶发漏着：完全随机选择一步
        if limits.blunder_rate > 0 and self._rng.random() < limits.blunder_rate:
            return self._rng.choice(list(scores.keys()))
        if limits.noise_cp > 0:
            temperature = max(12, limits.noise_cp)
            weights = []
            moves = list(scores.keys())
            for m in moves:
                weights.append(2.718281828 ** ((scores[m] - best_score) / temperature))
            return self._rng.choices(moves, weights=weights, k=1)[0]
        # 同分随机，避免每局完全一样
        top = [m for m, s in scores.items() if s == best_score]
        return self._rng.choice(top) if top else fallback

    # ------------------------------------------------------------------
    # 负极大值搜索
    # ------------------------------------------------------------------
    def _negamax(self, board: Board, depth: int, alpha: int, beta: int, ply: int) -> int:
        self.nodes += 1
        self._check_abort()
        if board.halfmove >= 120:
            return 0
        if ply > 60:
            return evaluate_for_side(board, board.side)

        in_check = board.in_check()
        if in_check and ply < 18:
            depth += 1
        if depth <= 0:
            return self._qsearch(board, alpha, beta, ply, 0)

        alpha_orig = alpha
        key = board.hash
        tt_move = None
        entry = self.tt.get(key)
        if entry is not None:
            e_depth, e_score, e_flag, e_move = entry
            tt_move = e_move
            if e_depth >= depth:
                score = self._from_tt(e_score, ply)
                if e_flag == TT_EXACT:
                    return score
                if e_flag == TT_LOWER:
                    if score > alpha:
                        alpha = score
                elif e_flag == TT_UPPER:
                    if score < beta:
                        beta = score
                if alpha >= beta:
                    return score

        moves = self._order_moves(board, board.pseudo_moves(), tt_move, ply)
        side = board.side
        best = -INF
        best_move: Optional[Move] = None
        legal_count = 0

        for move in moves:
            captured = board.squares[move[1]]
            undo = board.make_move(move)
            if board.in_check(side):
                board.unmake_move(move, undo)
                continue
            legal_count += 1
            score = -self._negamax(board, depth - 1, -beta, -alpha, ply + 1)
            board.unmake_move(move, undo)
            if score > best:
                best = score
                best_move = move
            if score > alpha:
                alpha = score
            if alpha >= beta:
                if captured == 0:
                    killers = self.killers[ply] if ply < len(self.killers) else None
                    if killers is not None:
                        if killers[0] != move:
                            killers[1] = killers[0]
                            killers[0] = move
                    hkey = (side, move[0], move[1])
                    self.history[hkey] = min(200_000, self.history.get(hkey, 0) + depth * depth)
                break

        if legal_count == 0:
            return -MATE + ply
        if best_move is not None:
            flag = TT_EXACT
            if best <= alpha_orig:
                flag = TT_UPPER
            elif best >= beta:
                flag = TT_LOWER
            self.tt[key] = (depth, self._to_tt(best, ply), flag, best_move)
        return best

    # ------------------------------------------------------------------
    # 静态搜索
    # ------------------------------------------------------------------
    def _qsearch(self, board: Board, alpha: int, beta: int, ply: int, qdepth: int) -> int:
        self.nodes += 1
        self._check_abort()
        if board.halfmove >= 120:
            return 0
        if qdepth >= 6:
            return evaluate_for_side(board, board.side)

        side = board.side
        in_check = board.in_check()
        if in_check:
            moves = board.pseudo_moves()
        else:
            stand = evaluate_for_side(board, side)
            if stand >= beta:
                return stand
            if stand > alpha:
                alpha = stand
            moves = board.pseudo_moves(captures_only=True)

        moves = self._order_moves(board, moves, None, min(ply, 63))
        legal_count = 0
        for move in moves:
            undo = board.make_move(move)
            if board.in_check(side):
                board.unmake_move(move, undo)
                continue
            legal_count += 1
            score = -self._qsearch(board, -beta, -alpha, ply + 1, qdepth + 1)
            board.unmake_move(move, undo)
            if score >= beta:
                return beta
            if score > alpha:
                alpha = score
        if in_check and legal_count == 0:
            return -MATE + ply
        return alpha

    # ------------------------------------------------------------------
    # 辅助
    # ------------------------------------------------------------------
    def _order_moves(
        self, board: Board, moves: List[Move], tt_move: Optional[Move], ply: int
    ) -> List[Move]:
        killers = self.killers[ply] if ply < len(self.killers) else (None, None)
        side = board.side
        scored = []
        for move in moves:
            if move == tt_move:
                score = 1 << 40
            else:
                captured = board.squares[move[1]]
                if captured:
                    score = 1_000_000 + PIECE_VALUES[abs(captured)] * 16 - PIECE_VALUES[abs(board.squares[move[0]])]
                elif killers and move == killers[0]:
                    score = 800_000
                elif killers and move == killers[1]:
                    score = 700_000
                else:
                    score = self.history.get((side, move[0], move[1]), 0)
            scored.append((score, move))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [move for _, move in scored]

    def _check_abort(self) -> None:
        if self._stop:
            raise SearchCancelled()
        if self._deadline is not None and (self.nodes & 511) == 0:
            if time.perf_counter() >= self._deadline:
                raise _TimeUp()

    @staticmethod
    def _to_tt(score: int, ply: int) -> int:
        if score > MATE_BOUND:
            return score + ply
        if score < -MATE_BOUND:
            return score - ply
        return score

    @staticmethod
    def _from_tt(score: int, ply: int) -> int:
        if score > MATE_BOUND:
            return score - ply
        if score < -MATE_BOUND:
            return score + ply
        return score
