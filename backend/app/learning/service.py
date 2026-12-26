"""Learning glue. Rewards are computed on the server from real outcomes; users can never submit them."""

import uuid
from datetime import datetime

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import BanditDecision, ModelVersion, RewardEvent
from app.learning.bandit import LinTS
from app.learning.context import DIM, encode

ARMS = ["semantic_heavy", "distance_heavy", "trust_history_heavy"]
MODEL_NAME = "linear_thompson_sampling"


def speed_score(created_at: datetime, completed_at: datetime) -> float:
    """1.0 if completed within a day, falling linearly to 0 at 14 days."""
    days = max((completed_at - created_at).total_seconds() / 86400, 0.0)
    return max(0.0, 1.0 - days / 14.0)


def reward_value(completed: bool, usefulness_1_to_5: int | None, speed: float) -> float:
    """Spec 10.7: 0.5 completion + 0.3 usefulness + 0.2 speed, normalised to 0..1.
    Usefulness and speed only count when the exchange actually completed."""
    if not completed:
        return 0.0
    u = 0.0 if usefulness_1_to_5 is None else (usefulness_1_to_5 - 1) / 4.0
    return round(0.5 + 0.3 * u + 0.2 * speed, 4)


def record_reward(db: Session, decision_id: uuid.UUID | None, value: float, outcome_type: str) -> bool:
    """One reward per decision (idempotent). No-op when the exchange did not come from a logged decision."""
    if decision_id is None:
        return False
    if db.scalar(select(RewardEvent.id).where(RewardEvent.decision_id == decision_id)):
        return False
    db.add(RewardEvent(decision_id=decision_id, reward_value=value, outcome_type=outcome_type))
    return True


def build_policy(db: Session, v: float = 0.3) -> LinTS:
    """Rebuild the policy by replaying every rewarded decision in the order its reward arrived.
    The database is the single source of truth, so the model is always auditable and never out of sync."""
    policy = LinTS(ARMS, DIM, v=v)
    rows = db.execute(
        select(BanditDecision.request_context, BanditDecision.strategy_chosen, RewardEvent.reward_value)
        .join(RewardEvent, RewardEvent.decision_id == BanditDecision.id)
        .order_by(RewardEvent.created_at, RewardEvent.id)
    ).all()
    for ctx, arm, reward in rows:
        feats = ctx.get("features") if isinstance(ctx, dict) else None
        if arm in policy.arms and feats and len(feats) == DIM:  # skip rows from an older feature layout
            policy.update(arm, np.asarray(feats, dtype=float), float(reward))
    return policy


def current_model_version(db: Session) -> ModelVersion:
    """Bumps every 10 rewards so each decision records which policy state made it."""
    n = db.scalar(select(func.count()).select_from(RewardEvent)) or 0
    version = f"v{1 + n // 10}"
    mv = db.scalar(
        select(ModelVersion).where(ModelVersion.name == MODEL_NAME, ModelVersion.version == version)
    )
    if mv is None:
        mv = ModelVersion(name=MODEL_NAME, version=version, artifact_ref=f"replay:{n}-rewards")
        db.add(mv)
        db.flush()
    return mv


def choose_arm(db: Session, ctx: dict) -> tuple[str, uuid.UUID]:
    """Pick a ranking preset for this request and log the decision (context, propensity, model version)."""
    x = encode(ctx)
    policy = build_policy(db)
    arm = policy.choose(x)
    mv = current_model_version(db)
    decision = BanditDecision(
        request_context={"raw": ctx, "features": x.tolist(), "dim": DIM},
        strategy_chosen=arm,
        propensity=policy.propensities(x)[arm],
        model_version_id=mv.id,
    )
    db.add(decision)
    db.flush()
    return arm, decision.id
