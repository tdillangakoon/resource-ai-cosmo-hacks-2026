"""Pure ranking functions (spec 10.4). No DB, no network: easy to unit test and reuse in ml/."""

import math
from dataclasses import dataclass

EARTH_RADIUS_KM = 6371.0088


@dataclass(frozen=True)
class Weights:
    semantic: float = 0.45  # the "relevance" slot: hybrid of meaning + keyword match
    proximity: float = 0.25
    condition: float = 0.15
    freshness: float = 0.10
    trust: float = 0.05


# Starting values from the spec. Tune on the labelled queries (ml/evaluate.py).
DEFAULT_WEIGHTS = Weights()
# Presets for the P2 bandit. It may only choose among these and never overrides hard filters.
PRESETS = {
    "balanced": DEFAULT_WEIGHTS,
    "semantic_heavy": Weights(0.65, 0.15, 0.10, 0.07, 0.03),
    "distance_heavy": Weights(0.30, 0.45, 0.10, 0.10, 0.05),
    "trust_history_heavy": Weights(0.35, 0.15, 0.10, 0.10, 0.30),
}

# Blend of the two relevance signals. Keyword gets a real share so exact words still win.
SEMANTIC_SHARE = 0.7

CONDITION_SCORES = {"new": 1.0, "good": 0.8, "fair": 0.5, "worn": 0.3}
UNKNOWN_DISTANCE_PROXIMITY = 0.5  # neutral when a listing or the searcher has no location


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def proximity_score(distance_km: float | None) -> float:
    if distance_km is None:
        return UNKNOWN_DISTANCE_PROXIMITY
    return 1.0 / (1.0 + max(distance_km, 0.0) / 10.0)


def condition_score(condition: str) -> float:
    return CONDITION_SCORES.get(condition, 0.5)


def freshness_score(age_days: float) -> float:
    return 1.0 / (1.0 + max(age_days, 0.0) / 30.0)


def trust_score(owner_completed_exchanges: int) -> float:
    return min(max(owner_completed_exchanges, 0) / 5.0, 1.0)


def relevance(semantic_sim: float | None, keyword: float | None) -> float:
    """Combine cosine similarity and normalised keyword rank (both 0..1). Missing signal => use the other."""
    if semantic_sim is None and keyword is None:
        return 0.0
    if semantic_sim is None:
        return keyword or 0.0
    if keyword is None:
        return max(semantic_sim, 0.0)
    return SEMANTIC_SHARE * max(semantic_sim, 0.0) + (1 - SEMANTIC_SHARE) * keyword


def total_score(
    rel: float,
    distance_km: float | None,
    condition: str,
    age_days: float,
    owner_completed: int,
    weights: Weights = DEFAULT_WEIGHTS,
) -> float:
    return (
        weights.semantic * rel
        + weights.proximity * proximity_score(distance_km)
        + weights.condition * condition_score(condition)
        + weights.freshness * freshness_score(age_days)
        + weights.trust * trust_score(owner_completed)
    )
