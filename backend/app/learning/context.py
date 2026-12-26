"""Context for the ranking bandit (spec 10.7). Small, interpretable features: the data is tiny, so we keep d low."""

from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np

COLOMBO = ZoneInfo("Asia/Colombo")
HOME = {"appliances", "furniture", "kitchen"}
STUDY = {"books", "stationery", "lab", "uniforms", "electronics"}

FEATURES = [
    "bias",
    "urgent",
    "radius_near",  # searching within 5 km
    "radius_mid",  # within 25 km (wider or no limit is the baseline)
    "time_day",  # 06:00-17:00 Colombo time
    "time_evening",  # 17:00-22:00 (night is the baseline)
    "filter_donate",
    "filter_other_type",  # swap / borrow / sell (no type filter is the baseline)
    "category_home",
    "category_study",  # other or no category is the baseline
]
DIM = len(FEATURES)


def build_context(
    *,
    urgent: bool,
    radius_km: float | None,
    listing_type: str | None,
    category: str | None,
    now: datetime,
) -> dict:
    hour = now.astimezone(COLOMBO).hour
    return {
        "urgent": bool(urgent),
        "radius": "near"
        if radius_km is not None and radius_km <= 5
        else "mid"
        if radius_km is not None and radius_km <= 25
        else "far",
        "time": "day" if 6 <= hour < 17 else "evening" if 17 <= hour < 22 else "night",
        "type": "donate" if listing_type == "donate" else "other" if listing_type else "any",
        "category": "home" if category in HOME else "study" if category in STUDY else "other",
    }


def encode(ctx: dict) -> np.ndarray:
    return np.array(
        [
            1.0,
            float(ctx["urgent"]),
            float(ctx["radius"] == "near"),
            float(ctx["radius"] == "mid"),
            float(ctx["time"] == "day"),
            float(ctx["time"] == "evening"),
            float(ctx["type"] == "donate"),
            float(ctx["type"] == "other"),
            float(ctx["category"] == "home"),
            float(ctx["category"] == "study"),
        ]
    )
