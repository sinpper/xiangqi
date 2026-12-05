"""人机难度配置与自动强度匹配。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

from .constants import DIFFICULTY_LABELS
from .search import SearchLimits


@dataclass(frozen=True)
class Difficulty:
    level: int
    name: str
    rating: int
    max_depth: int
    time_ms: int
    noise_cp: int
    blunder_rate: float
    full_root: bool
    description: str

    def limits(self) -> SearchLimits:
        return SearchLimits(
            max_depth=self.max_depth,
            time_ms=self.time_ms,
            noise_cp=self.noise_cp,
            blunder_rate=self.blunder_rate,
            full_root=self.full_root,
        )


DIFFICULTIES: Dict[int, Difficulty] = {
    1: Difficulty(
        1, "入门", 700, 1, 350, 260, 0.22, True,
        "会看一步棋，偶尔漏子，适合第一次接触象棋的玩家。",
    ),
    2: Difficulty(
        2, "初级", 900, 2, 550, 160, 0.12, True,
        "能识别简单吃子和将军，偶尔走出软着。",
    ),
    3: Difficulty(
        3, "中级", 1150, 3, 900, 75, 0.04, True,
        "有基本的大局观，会保护子力并寻找战术。",
    ),
    4: Difficulty(
        4, "高级", 1400, 4, 1500, 15, 0.0, False,
        "更深层的搜索，擅长兑子与阵地战。",
    ),
    5: Difficulty(
        5, "大师", 1650, 5, 2200, 0, 0.0, False,
        "长期规划，计算精确，很少主动送子。",
    ),
    6: Difficulty(
        6, "特级大师", 1900, 6, 3200, 0, 0.0, False,
        "最强搜索深度，适合认真挑战。",
    ),
}


def difficulty(level: int) -> Difficulty:
    return DIFFICULTIES.get(int(level), DIFFICULTIES[3])


def level_for_rating(rating: float, offset: int = 20) -> int:
    """把估算棋力映射到难度：选择最接近“玩家 + 适当挑战”的档位。"""
    target = float(rating) + offset
    return min(
        DIFFICULTIES,
        key=lambda lv: abs(DIFFICULTIES[lv].rating - target),
    )


def level_label(level: int) -> str:
    return f"{DIFFICULTY_LABELS.get(level, '中级')}"


def difficulty_rows():
    return [DIFFICULTIES[i] for i in sorted(DIFFICULTIES)]
