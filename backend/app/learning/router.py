"""Learning observatory (spec FR-18). Admin only: ordinary users can never see or submit reward values."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import require_platform_admin
from app.core.ratelimit import rate_limit_user
from app.db.models import BanditDecision, ExchangeRequest, ModelVersion, RewardEvent, User
from app.db.session import get_db
from app.learning import simulator
from app.learning.context import FEATURES, encode
from app.learning.service import ARMS, build_policy
from app.search.ranking import PRESETS

router = APIRouter(prefix="/learning", tags=["learning"], dependencies=[Depends(require_platform_admin)])

CAVEAT = (
    "Only decisions that led to a request can ever receive a reward, so the policy learns from outcomes of "
    "requested items, not from what people ignored. Real volumes are small: read these numbers as a log, not proof."
)
EXAMPLE_CONTEXTS = {
    "default": {"urgent": False, "radius": "far", "time": "night", "type": "any", "category": "other"},
    "urgent_nearby": {"urgent": True, "radius": "near", "time": "day", "type": "any", "category": "other"},
    "study_item": {"urgent": False, "radius": "far", "time": "day", "type": "any", "category": "study"},
    "household_item": {
        "urgent": False,
        "radius": "mid",
        "time": "evening",
        "type": "donate",
        "category": "home",
    },
}


class SimulateIn(BaseModel):
    n_users: int = Field(default=1500, ge=200, le=3000)
    seeds: int = Field(default=5, ge=1, le=10)
    delay: int = Field(default=20, ge=0, le=100)
    v: float = Field(default=0.3, gt=0, le=2)


@router.get("/metrics")
def metrics(db: Session = Depends(get_db)):
    decisions = db.scalar(select(func.count()).select_from(BanditDecision)) or 0
    rewarded = db.scalar(select(func.count()).select_from(RewardEvent)) or 0
    with_exchange = (
        db.scalar(
            select(func.count(func.distinct(ExchangeRequest.decision_id))).where(
                ExchangeRequest.decision_id.is_not(None)
            )
        )
        or 0
    )
    by_strategy = {a: {"decisions": 0, "rewarded": 0, "mean_reward": None} for a in ARMS}
    rows = db.execute(
        select(
            BanditDecision.strategy_chosen,
            func.count(BanditDecision.id),
            func.count(RewardEvent.id),
            func.avg(RewardEvent.reward_value),
        )
        .outerjoin(RewardEvent, RewardEvent.decision_id == BanditDecision.id)
        .group_by(BanditDecision.strategy_chosen)
    ).all()
    for arm, n, n_rewarded, avg in rows:
        by_strategy[arm] = {
            "decisions": n,
            "rewarded": n_rewarded,
            "mean_reward": None if avg is None else round(float(avg), 4),
        }
    values = [
        float(v)
        for v in db.scalars(select(RewardEvent.reward_value).order_by(RewardEvent.created_at, RewardEvent.id))
    ]
    running, total = [], 0.0
    for i, v in enumerate(values, 1):
        total += v
        running.append(round(total / i, 4))
    step = max(1, len(running) // 200)
    mv = db.scalar(select(ModelVersion).order_by(ModelVersion.created_at.desc()))
    return {
        "enabled": get_settings().adaptive_ranking,
        "decisions_total": decisions,
        "decisions_with_a_request": with_exchange,
        "decisions_without_a_request": decisions - with_exchange,
        "rewards_recorded": rewarded,
        "outcomes_pending": max(with_exchange - rewarded, 0),
        "by_strategy": by_strategy,
        "cumulative_mean_reward": [{"n": i + 1, "mean": running[i]} for i in range(0, len(running), step)],
        "model_version": f"{mv.name} {mv.version}" if mv else None,
        "caveat": CAVEAT,
    }


@router.get("/policy")
def policy(db: Session = Depends(get_db)):
    p = build_policy(db)
    return {
        "enabled": get_settings().adaptive_ranking,
        "model": "linear Thompson sampling, one linear model per ranking preset",
        "features": FEATURES,
        "updates_per_arm": p.n,
        "arms": {
            a: {
                "weights": vars(PRESETS[a]),
                "expected_reward_by_context": {
                    name: round(p.expected_reward(a, encode(ctx)), 4)
                    for name, ctx in EXAMPLE_CONTEXTS.items()
                },
            }
            for a in ARMS
        },
        "static_baseline_weights": vars(PRESETS["balanced"]),
        "note": "Expected rewards stay near zero until real outcomes arrive. Hard filters are never changed by the policy.",
    }


@router.post("/simulate", dependencies=[Depends(rate_limit_user("simulate", 3, 60))])
def simulate(body: SimulateIn | None = None, _: User = Depends(require_platform_admin)):
    """Runs the labelled SYNTHETIC simulator (a few seconds). Results describe invented users only."""
    body = body or SimulateIn()
    return simulator.run_experiment(body.n_users, body.seeds, body.delay, body.v)
