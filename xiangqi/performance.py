"""对局表现分析：用轻量搜索估算玩家的平均损失与准确率。"""
from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Optional

from .board import Board
from .constants import move_from_uci, uci_from_move
from .search import MATE_BOUND, SearchLimits, XiangqiEngine


def analyze_moves(
    initial_fen: str,
    moves: List[Dict[str, Any]],
    player_side: int,
    budget_ms: int = 1200,
) -> Dict[str, Any]:
    """快速逐手分析玩家着法。

    每步用 depth=2 的根节点全宽搜索，比较实际着法与引擎最佳着法的评分，
    得到近似 centipawn loss (ACPL)、准确率和漏着率。整个过程有时间上限，
    不会阻塞太久。
    """
    started = time.perf_counter()
    deadline = started + max(0.2, budget_ms / 1000.0)
    board = Board(initial_fen)
    engine = XiangqiEngine()
    losses: List[int] = []
    move_accuracies: List[float] = []
    details: List[Dict[str, Any]] = []
    blunders = 0
    good = 0

    for index, item in enumerate(moves):
        try:
            move = move_from_uci(str(item.get("uci", "")))
        except Exception:
            break
        if not board.is_legal(move):
            break
        side = board.side
        played_score: Optional[int] = None
        best_score: Optional[int] = None
        best_move = None
        if side == player_side:
            remaining_ms = int((deadline - time.perf_counter()) * 1000)
            if remaining_ms <= 8:
                break
            result = engine.search(
                board.copy(),
                SearchLimits(
                    max_depth=2,
                    time_ms=min(90, remaining_ms),
                    full_root=True,
                ),
            )
            if result.scores and move in result.scores:
                best_move, best_score = max(result.scores.items(), key=lambda kv: kv[1])
                played_score = result.scores[move]
                if best_score is not None and played_score is not None:
                    raw_loss = max(0, best_score - played_score)
                    if best_score > MATE_BOUND or played_score < -MATE_BOUND:
                        loss = 600 if raw_loss > 0 else 0
                    else:
                        loss = min(600, raw_loss)
                    losses.append(loss)
                    move_accuracies.append(100.0 * math.exp(-loss / 260.0))
                    if loss >= 200:
                        blunders += 1
                    elif loss <= 25:
                        good += 1
                    details.append(
                        {
                            "ply": index + 1,
                            "uci": item.get("uci"),
                            "zh": item.get("zh"),
                            "loss": loss,
                            "best_uci": (
                                uci_from_move(best_move[0], best_move[1])
                                if best_move is not None else None
                            ),
                        }
                    )
        board.make_move(move)

    analyzed = len(losses)
    if analyzed:
        acpl = sum(losses) / analyzed
        accuracy = sum(move_accuracies) / analyzed
        blunder_rate = blunders / analyzed
        quality = 2280 - 4.4 * acpl - 620 * blunder_rate
        quality = int(max(400, min(2250, quality)))
    else:
        acpl = None
        accuracy = None
        blunder_rate = None
        quality = None
    return {
        "analyzed": analyzed,
        "acpl": round(acpl, 1) if acpl is not None else None,
        "accuracy": round(accuracy, 1) if accuracy is not None else None,
        "blunders": blunders,
        "blunder_rate": round(blunder_rate, 3) if blunder_rate is not None else None,
        "good_moves": good,
        "quality_rating": quality,
        "details": details,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
    }
