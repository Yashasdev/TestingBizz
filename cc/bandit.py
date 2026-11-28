"""Thompson-sampling bandit: hands the day's few post slots to the strategies most worth testing.

Each strategy's true fitness is uncertain. We draw one plausible value for each from a normal
belief (wide when it has few posts, narrow when it has many) and give slots to the highest draws.
Unproven strategies get tried because their wide beliefs sometimes draw high; proven duds rarely do.
"""
from __future__ import annotations

import math
import random

from .fitness import StrategyScore

PRIOR_SD = 0.5


def allocate(strategy_ids: list[str], scores: dict[str, StrategyScore], slots: int,
             rng: random.Random, k: float = 2.0) -> list[str]:
    draws = []
    for sid in strategy_ids:
        sc = scores.get(sid)
        mean = sc.fitness if sc else 1.0
        n = sc.n_eff if sc else 0.0
        draws.append((rng.gauss(mean, PRIOR_SD / math.sqrt(n + k)), sid))
    draws.sort(reverse=True)
    return [sid for _, sid in draws[:slots]]
