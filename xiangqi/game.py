"""一局象棋的状态、规则结算与记录数据。"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from .board import Board, Move, Undo
from .constants import (
    BLACK, CANNON, KING, PAWN, PIECE_NAMES, RED, SIDE_NAMES, enemy, rc,
    uci_from_move,
)
from .notation import move_to_chinese


@dataclass
class GameResult:
    winner: Optional[int]
    reason: str
    text: str

    @property
    def is_draw(self) -> bool:
        return self.winner is None and self.reason not in ("abandoned",)


@dataclass
class MoveRecord:
    ply: int
    side: int
    frm: int
    to: int
    piece: int
    captured: int
    uci: str
    zh: str
    elapsed_ms: int
    timestamp: str
    fen_before: str
    fen_after: str
    undo: Undo = field(repr=False)

    @property
    def move(self) -> Move:
        return (self.frm, self.to)

    def to_dict(self) -> dict:
        return {
            "ply": self.ply,
            "side": "red" if self.side == RED else "black",
            "uci": self.uci,
            "zh": self.zh,
            "piece": PIECE_NAMES[self.side][abs(self.piece)],
            "captured": (
                PIECE_NAMES[BLACK if self.side == RED else RED][abs(self.captured)]
                if self.captured else None
            ),
            "elapsed_ms": self.elapsed_ms,
            "timestamp": self.timestamp,
            "fen_before": self.fen_before,
            "fen_after": self.fen_after,
        }


class Game:
    def __init__(
        self,
        player_side: int = RED,
        ai_level: int = 3,
        auto_mode: bool = False,
        player_name: str = "棋手",
        ai_name: str = "电脑",
        initial_fen: Optional[str] = None,
        mode: str = "ai",
    ):
        self.id = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
        self.board = Board(initial_fen)
        self.initial_fen = self.board.to_fen()
        self.mode = "human" if mode == "human" else "ai"
        self.player_side = player_side
        self.ai_side = enemy(player_side)
        self.ai_level = ai_level
        self.auto_mode = auto_mode
        self.player_name = player_name
        self.ai_name = ai_name
        self.moves: List[MoveRecord] = []
        self.result: Optional[GameResult] = None
        self.started_at = datetime.now()
        self.ended_at: Optional[datetime] = None
        self._started_perf = time.perf_counter()
        self._ended_perf: Optional[float] = None
        self._turn_started = time.perf_counter()
        self._position_counts: Dict[int, int] = {self.board.hash: 1}
        self.last_move: Optional[Move] = None
        self.last_piece: int = 0
        self.last_captured: int = 0

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------
    @property
    def turn(self) -> int:
        return self.board.side

    @property
    def player_turn(self) -> bool:
        return self.board.side == self.player_side and self.result is None

    @property
    def ai_turn(self) -> bool:
        return self.board.side == self.ai_side and self.result is None

    @property
    def is_over(self) -> bool:
        return self.result is not None

    @property
    def move_count(self) -> int:
        return len(self.moves)

    def elapsed_seconds(self) -> int:
        if self._ended_perf is not None:
            return max(0, int(self._ended_perf - self._started_perf))
        return max(0, int(time.perf_counter() - self._started_perf))

    def turn_elapsed_ms(self) -> int:
        return max(0, int((time.perf_counter() - self._turn_started) * 1000))

    def player_moves(self) -> List[MoveRecord]:
        return [m for m in self.moves if m.side == self.player_side]

    def move_pairs(self):
        pairs = []
        i = 0
        while i < len(self.moves):
            red = None
            black = None
            if self.moves[i].side == RED:
                red = self.moves[i]
                i += 1
                if i < len(self.moves) and self.moves[i].side == BLACK:
                    black = self.moves[i]
                    i += 1
            else:
                black = self.moves[i]
                i += 1
            pairs.append((len(pairs) + 1, red, black))
        return pairs

    # ------------------------------------------------------------------
    # 行棋
    # ------------------------------------------------------------------
    def apply_move(self, move: Move, by_player: bool, elapsed_ms: Optional[int] = None) -> Optional[MoveRecord]:
        if self.result is not None:
            return None
        expected = self.player_side if by_player else self.ai_side
        if self.board.side != expected:
            return None
        if not self.board.is_legal(move):
            return None

        frm, to = move
        piece = self.board.squares[frm]
        captured = self.board.squares[to]
        fen_before = self.board.to_fen()
        zh = move_to_chinese(self.board, move)
        undo = self.board.make_move(move)
        record = MoveRecord(
            ply=len(self.moves) + 1,
            side=expected,
            frm=frm,
            to=to,
            piece=piece,
            captured=captured,
            uci=uci_from_move(frm, to),
            zh=zh,
            elapsed_ms=self.turn_elapsed_ms() if elapsed_ms is None else max(0, int(elapsed_ms)),
            timestamp=datetime.now().isoformat(timespec="seconds"),
            fen_before=fen_before,
            fen_after=self.board.to_fen(),
            undo=undo,
        )
        self.moves.append(record)
        self.last_move = move
        self.last_piece = piece
        self.last_captured = captured
        self._position_counts[self.board.hash] = self._position_counts.get(self.board.hash, 0) + 1
        self._turn_started = time.perf_counter()
        self._check_finish()
        return record

    def _check_finish(self) -> None:
        if self.result is not None:
            return
        if not self.board.has_legal_moves():
            winner = enemy(self.board.side)
            reason = "checkmate" if self.board.in_check() else "stalemate"
            label = "绝杀" if reason == "checkmate" else "困毙"
            self._finish(GameResult(winner, reason, f"{SIDE_NAMES[winner]}胜 · {label}"))
            return
        if self._position_counts.get(self.board.hash, 0) >= 3:
            self._finish(GameResult(None, "repetition", "和棋 · 三次重复局面"))
            return
        if self.board.halfmove >= 120:
            self._finish(GameResult(None, "sixty_move", "和棋 · 60 回合自然限着"))

    def resign(self, side: Optional[int] = None) -> None:
        if self.result is not None:
            return
        side = self.player_side if side is None else side
        winner = enemy(side)
        self._finish(GameResult(winner, "resign", f"{SIDE_NAMES[winner]}胜 · 认输"))

    def abandon(self) -> None:
        if self.result is None:
            self._finish(GameResult(None, "abandoned", "未完成"))

    def _finish(self, result: GameResult) -> None:
        self.result = result
        self.ended_at = datetime.now()
        self._ended_perf = time.perf_counter()

    # ------------------------------------------------------------------
    # 悔棋
    # ------------------------------------------------------------------
    def undo_last(self) -> bool:
        if not self.moves:
            return False
        record = self.moves.pop()
        self.board.unmake_move(record.move, record.undo)
        count = self._position_counts.get(self.board.hash, 0) - 1
        if count <= 0:
            self._position_counts.pop(self.board.hash, None)
        else:
            self._position_counts[self.board.hash] = count
        self.last_move = self.moves[-1].move if self.moves else None
        self.last_piece = self.moves[-1].piece if self.moves else 0
        self.last_captured = self.moves[-1].captured if self.moves else 0
        self.result = None
        self.ended_at = None
        self._ended_perf = None
        self._turn_started = time.perf_counter()
        return True

    def undo_for_player(self) -> int:
        """退回到玩家走棋的局面，返回撤销的步数。"""
        if not self.moves:
            return 0
        # 轮到黑方（电脑）说明玩家刚走完，撤一步；否则撤两步（电脑+玩家）
        count = 1 if self.board.side == self.ai_side else 2
        count = min(count, len(self.moves))
        done = 0
        for _ in range(count):
            if not self.undo_last():
                break
            done += 1
        return done

    # ------------------------------------------------------------------
    # 记录
    # ------------------------------------------------------------------
    def build_record(
        self,
        rating_before: Optional[int] = None,
        rating_after: Optional[int] = None,
        accuracy: Optional[float] = None,
        acpl: Optional[float] = None,
        blunders: Optional[int] = None,
        note: str = "",
    ) -> dict:
        result = self.result or GameResult(None, "abandoned", "未完成")
        return {
            "format": "xiangqi-record",
            "version": 1,
            "id": self.id,
            "started_at": self.started_at.isoformat(timespec="seconds"),
            "ended_at": (self.ended_at or datetime.now()).isoformat(timespec="seconds"),
            "duration_seconds": self.elapsed_seconds(),
            "mode": self.mode,
            "player_side": "red" if self.player_side == RED else "black",
            "player_name": self.player_name,
            "ai_name": self.ai_name,
            "ai_level": self.ai_level,
            "auto_mode": self.auto_mode,
            "result": {
                "winner": (
                    "red" if result.winner == RED else "black" if result.winner == BLACK else None
                ),
                "reason": result.reason,
                "text": result.text,
            },
            "rating_before": rating_before,
            "rating_after": rating_after,
            "rating_delta": (
                rating_after - rating_before
                if rating_before is not None and rating_after is not None else None
            ),
            "accuracy": accuracy,
            "acpl": acpl,
            "blunders": blunders,
            "initial_fen": self.initial_fen,
            "final_fen": self.board.to_fen(),
            "moves": [m.to_dict() for m in self.moves],
            "note": note,
        }
