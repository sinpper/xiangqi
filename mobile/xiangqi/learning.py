"""轻量机器学习：棋力回归、难度 bandit 与开局偏好学习。

不依赖 numpy / PyTorch，全部为纯 Python 增量模型，适合桌面小游戏：
- RidgeRegressor：标准化 + 批量梯度下降的岭回归，用来从对局表现估算棋力。
- 难度 bandit：按每个难度档的历史胜负与玩家评分，选择最接近目标胜率的档位。
- 开局 bandit：记录 AI 在常见开局中的胜负，用 UCB 选择更有效的开局着法。

模型状态保存到 records/profile.json 的 ``ml`` 字段，随对局自动更新，不增加
额外的模型文件或第三方依赖。
"""
from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .ai import DIFFICULTIES, level_for_rating
from .board import Board
from .constants import BLACK, RED, move_from_uci, uci_from_move

ML_VERSION = 1

FEATURE_NAMES = ("acpl", "accuracy", "blunder_rate", "score", "moves")


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _sigmoid(value: float) -> float:
    if value >= 0:
        z = math.exp(-min(60.0, value))
        return 1.0 / (1.0 + z)
    z = math.exp(max(-60.0, value))
    return z / (1.0 + z)


def _logit(probability: float) -> float:
    p = _clamp(float(probability), 1e-6, 1.0 - 1e-6)
    return math.log(p / (1.0 - p))


class RidgeRegressor:
    """标准化特征上的岭回归，纯 Python 实现。"""

    def __init__(self, l2: float = 1.2, epochs: int = 420, lr: float = 0.06):
        self.l2 = float(l2)
        self.epochs = int(epochs)
        self.lr = float(lr)
        self.means: List[float] = []
        self.stds: List[float] = []
        self.weights: List[float] = []
        self.bias = 0.0
        self.trained = False

    def fit(self, features: Sequence[Sequence[float]], targets: Sequence[float]) -> "RidgeRegressor":
        rows = [list(map(float, row)) for row in features if row]
        ys = [float(value) for value in targets]
        if not rows or len(rows) != len(ys):
            return self
        width = len(rows[0])
        rows = [row for row in rows if len(row) == width]
        ys = ys[: len(rows)]
        if not rows:
            return self

        self.means = [sum(row[j] for row in rows) / len(rows) for j in range(width)]
        self.stds = []
        for j in range(width):
            variance = sum((row[j] - self.means[j]) ** 2 for row in rows) / len(rows)
            self.stds.append(max(1e-6, math.sqrt(variance)))
        normalised = [
            [(row[j] - self.means[j]) / self.stds[j] for j in range(width)]
            for row in rows
        ]

        self.weights = [0.0] * width
        self.bias = sum(ys) / len(ys)
        n = float(len(normalised))
        for _ in range(self.epochs):
            grad_w = [0.0] * width
            grad_b = 0.0
            for row, target in zip(normalised, ys):
                prediction = self.bias + sum(w * x for w, x in zip(self.weights, row))
                error = prediction - target
                grad_b += error
                for j in range(width):
                    grad_w[j] += error * row[j]
            self.bias -= self.lr * grad_b / n
            for j in range(width):
                grad = grad_w[j] / n + self.l2 * self.weights[j]
                self.weights[j] -= self.lr * grad
        self.trained = True
        return self

    def predict(self, features: Sequence[float]) -> Optional[float]:
        if not self.trained or not self.weights:
            return None
        row = list(map(float, features))
        if len(row) != len(self.weights):
            return None
        normalised = [
            (row[j] - self.means[j]) / self.stds[j] for j in range(len(row))
        ]
        return self.bias + sum(w * x for w, x in zip(self.weights, normalised))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "l2": self.l2,
            "epochs": self.epochs,
            "lr": self.lr,
            "means": [round(value, 6) for value in self.means],
            "stds": [round(value, 6) for value in self.stds],
            "weights": [round(value, 6) for value in self.weights],
            "bias": round(self.bias, 6),
            "trained": self.trained,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RidgeRegressor":
        model = cls(
            l2=float(data.get("l2", 1.2)),
            epochs=int(data.get("epochs", 420)),
            lr=float(data.get("lr", 0.06)),
        )
        model.means = [float(value) for value in data.get("means", [])]
        model.stds = [float(value) for value in data.get("stds", [])]
        model.weights = [float(value) for value in data.get("weights", [])]
        model.bias = float(data.get("bias", 0.0))
        model.trained = bool(data.get("trained", bool(model.weights)))
        return model


def _prior_samples() -> List[Tuple[List[float], float]]:
    """可解释的先验样本，让模型在没有历史对局时也能给出合理估计。"""
    rng = random.Random(20240517)
    samples: List[Tuple[List[float], float]] = []
    for _ in range(180):
        acpl = rng.uniform(15.0, 330.0)
        accuracy = _clamp(99.0 - acpl * 0.13 + rng.gauss(0.0, 6.0), 30.0, 99.0)
        blunder_rate = _clamp(rng.betavariate(1.4, 5.0) + acpl / 2400.0, 0.0, 0.75)
        score = rng.choice((0.0, 0.5, 1.0))
        moves = float(rng.randint(18, 180))
        rating = (
            2080.0
            - 4.6 * acpl
            - 3.6 * (100.0 - accuracy)
            - 520.0 * blunder_rate
            + 45.0 * (score - 0.5)
            - 0.4 * (moves - 60.0)
            + rng.gauss(0.0, 35.0)
        )
        samples.append(
            (
                [acpl, accuracy, blunder_rate, score, moves / 100.0],
                _clamp(rating, 400.0, 2250.0),
            )
        )
    return samples


def skill_features(
    acpl: Optional[float] = None,
    accuracy: Optional[float] = None,
    blunder_rate: Optional[float] = None,
    score: float = 0.5,
    moves: int = 60,
) -> List[float]:
    if acpl is None:
        acpl = max(0.0, (100.0 - float(accuracy or 60.0)) * 2.1)
    if accuracy is None:
        accuracy = _clamp(100.0 - float(acpl) * 0.13, 20.0, 99.0)
    if blunder_rate is None:
        blunder_rate = 0.0
    return [
        _clamp(float(acpl), 0.0, 900.0),
        _clamp(float(accuracy), 0.0, 100.0),
        _clamp(float(blunder_rate), 0.0, 1.0),
        _clamp(float(score), 0.0, 1.0),
        _clamp(float(moves), 3.0, 300.0) / 100.0,
    ]


def ensure_ml(data: Dict[str, Any]) -> Dict[str, Any]:
    """补齐旧档案的 ML 字段，并返回可修改的 ml 字典。"""
    ml = data.get("ml")
    if not isinstance(ml, dict):
        ml = {}
    ml.setdefault("version", ML_VERSION)
    ml.setdefault("samples", [])
    ml.setdefault("levels", {})
    ml.setdefault("openings", {})
    ml.setdefault("target_win_rate", 0.5)
    ml.setdefault("last_prediction", None)
    ml.setdefault("skill_model", None)
    ml.setdefault("trained_samples", 0)
    if not isinstance(ml["samples"], list):
        ml["samples"] = []
    if not isinstance(ml["levels"], dict):
        ml["levels"] = {}
    if not isinstance(ml["openings"], dict):
        ml["openings"] = {}
    data["ml"] = ml
    return ml


def _build_model(ml: Dict[str, Any]) -> RidgeRegressor:
    model = RidgeRegressor()
    rows = [list(item.get("x", [])) for item in ml.get("samples", []) if isinstance(item, dict)]
    labels = [float(item.get("y", 1000)) for item in ml.get("samples", []) if isinstance(item, dict)]
    prior = _prior_samples()
    all_rows = [row for row, _ in prior] + rows
    all_labels = [label for _, label in prior] + labels
    model.fit(all_rows, all_labels)
    ml["skill_model"] = model.to_dict()
    ml["trained_samples"] = len(rows)
    return model


def train_skill_model(data: Dict[str, Any], force: bool = False) -> Optional[RidgeRegressor]:
    ml = ensure_ml(data)
    raw = ml.get("skill_model")
    if not force and isinstance(raw, dict) and raw.get("trained"):
        return RidgeRegressor.from_dict(raw)
    return _build_model(ml)


def predict_rating(
    data: Dict[str, Any],
    features: Sequence[float],
    fallback: float = 1000.0,
) -> int:
    model = train_skill_model(data)
    prediction = model.predict(features) if model is not None else None
    if prediction is None:
        return int(round(_clamp(fallback, 400.0, 2400.0)))
    return int(round(_clamp(prediction, 400.0, 2400.0)))


def _level_stats(ml: Dict[str, Any], level: int) -> List[float]:
    stats = ml["levels"].setdefault(str(int(level)), [0.0, 0.0, 0.0])
    while len(stats) < 3:
        stats.append(0.0)
    return stats


def recommend_level(data: Dict[str, Any], rating: float) -> int:
    """选择最接近目标胜率的难度档，未见过的档位用评分先验。"""
    ml = ensure_ml(data)
    games = int(data.get("games", 0) or 0)
    target = float(ml.get("target_win_rate", 0.5))
    target = _clamp(target, 0.2, 0.8)
    if games < 2 and not any(any(value for value in stats) for stats in ml["levels"].values()):
        return level_for_rating(rating, offset=10)

    best_level = 3
    best_score = 10.0**9
    for level in sorted(DIFFICULTIES):
        wins, losses, draws = _level_stats(ml, level)
        n = wins + losses + draws
        # Beta(2,2) 平滑后的玩家胜率，平局按半分计。
        probability = (wins + 0.5 * draws + 2.0) / (n + 4.0)
        context = (float(rating) - DIFFICULTIES[level].rating) / 350.0
        adjusted = _sigmoid(_logit(probability) + context)
        # 未探索档位给一点 UCB 奖励，避免只吃老数据。
        exploration = 0.12 / math.sqrt(n + 1.0)
        objective = abs(adjusted - target) + exploration
        if objective < best_score:
            best_score = objective
            best_level = level
    return int(_clamp(best_level, 1, 6))


def observe_game(
    data: Dict[str, Any],
    features: Sequence[float],
    score: float,
    level: int,
    rating_before: float,
    opponent_rating: float,
    opening_key: Optional[str] = None,
) -> int:
    """记录一局的结果并增量更新模型，返回下一局推荐难度。"""
    ml = ensure_ml(data)
    expected = 1.0 / (1.0 + 10.0 ** ((float(opponent_rating) - float(rating_before)) / 400.0))
    performance = _clamp(
        float(rating_before) + 400.0 * (float(score) - expected),
        400.0,
        2350.0,
    )
    sample = {
        "x": [round(float(value), 4) for value in features],
        "y": int(round(performance)),
    }
    samples = list(ml.get("samples", []))
    samples.append(sample)
    ml["samples"] = samples[-80:]

    stats = _level_stats(ml, level)
    if score > 0.5:
        stats[0] += 1.0
    elif score < 0.5:
        stats[1] += 1.0
    else:
        stats[2] += 1.0

    if opening_key:
        opening = ml["openings"].setdefault(str(opening_key), [0.0, 0.0, 0.0])
        while len(opening) < 3:
            opening.append(0.0)
        if score > 0.5:
            opening[0] += 1.0
        elif score < 0.5:
            opening[1] += 1.0
        else:
            opening[2] += 1.0

    _build_model(ml)
    ml["last_prediction"] = int(round(performance))
    return recommend_level(data, float(data.get("rating", rating_before)))


def ml_summary(data: Dict[str, Any]) -> str:
    ml = ensure_ml(data)
    samples = len(ml.get("samples", []))
    prediction = ml.get("last_prediction")
    if prediction is None:
        return f"AI 学习模型 · 样本 {samples} 局 · 等待首局分析"
    target = int(round(float(ml.get("target_win_rate", 0.5)) * 100))
    return f"AI 学习模型 · 样本 {samples} 局 · 表现评分 {int(prediction)} · 目标胜率 {target}%"


# ----------------------------------------------------------------------
# 开局 bandit：只在高难度前两手启用，使用常见且合法的开局着法。
# ----------------------------------------------------------------------
_OPENING_RED = [
    "b2e2",  # 炮二平五
    "h2e2",  # 炮八平五
    "b0c2",  # 马八进七
    "h0g2",  # 马二进三
    "c3c4",  # 兵七进一
    "g3g4",  # 兵三进一
    "c0e2",  # 相三进五
    "g0e2",  # 相七进五
]

_OPENING_BLACK = {
    "b2e2": ["h9g7", "b9c7", "h7e7", "b7e7", "c6c5"],
    "h2e2": ["b9c7", "h9g7", "b7e7", "h7e7", "g6g5"],
    "b0c2": ["h9g7", "b9c7", "c6c5", "g6g5"],
    "h0g2": ["b9c7", "h9g7", "g6g5", "c6c5"],
    "c3c4": ["c6c5", "g6g5", "b7e7"],
    "g3g4": ["g6g5", "c6c5", "h7e7"],
    "c0e2": ["h9g7", "b9c7", "c6c5"],
    "g0e2": ["b9c7", "h9g7", "g6g5"],
}


def opening_candidates(
    side: int,
    history_ucis: Sequence[str],
    level: int,
) -> List[str]:
    if int(level) < 4:
        return []
    if side == RED and not history_ucis:
        return list(_OPENING_RED)
    if side == BLACK and len(history_ucis) == 1:
        return list(_OPENING_BLACK.get(history_ucis[0], []))
    return []


def opening_key(side: int, history_ucis: Sequence[str], uci: str) -> str:
    prefix = "r" if side == RED else "b"
    prior = history_ucis[0] if history_ucis else "-"
    return f"{prefix}:{prior}:{uci}"


def choose_opening(
    data: Dict[str, Any],
    side: int,
    history_ucis: Sequence[str],
    board: Board,
    level: int,
) -> Optional[Tuple[Tuple[int, int], str]]:
    """按 UCB 选择开局；没有合法候选时返回 None。"""
    candidates = opening_candidates(side, history_ucis, level)
    if not candidates:
        return None
    ml = ensure_ml(data)
    best: Optional[Tuple[float, Tuple[int, int], str]] = None
    for order, uci in enumerate(candidates):
        try:
            move = move_from_uci(uci)
        except Exception:
            continue
        if not board.is_legal(move):
            continue
        key = opening_key(side, history_ucis, uci)
        stats = ml["openings"].get(key, [0.0, 0.0, 0.0])
        while len(stats) < 3:
            stats.append(0.0)
        wins, losses, draws = stats[:3]
        n = wins + losses + draws
        probability = (wins + 0.5 * draws + 1.0) / (n + 2.0)
        exploration = 0.18 / math.sqrt(n + 1.0)
        score = probability + exploration - order * 0.0001
        if best is None or score > best[0]:
            best = (score, move, key)
    if best is None:
        return None
    return best[1], best[2]
