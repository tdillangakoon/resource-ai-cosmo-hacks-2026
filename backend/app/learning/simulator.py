"""Clearly-labelled SYNTHETIC simulator (spec 10.7): simulated users with hidden preferences, static weights vs
adaptive policy, identical candidates and random numbers for every policy, rewards delivered late.

Everything the simulator "learns" is a property of the invented user model below, not of real people.
Parameters were fixed before the first run; do not tune them until the adaptive policy wins."""

from dataclasses import dataclass

import numpy as np

from app.learning.bandit import LinTS
from app.learning.context import DIM, encode
from app.learning.service import reward_value
from app.search.ranking import PRESETS

ARMS = ["semantic_heavy", "distance_heavy", "trust_history_heavy"]
FEATURE_ORDER = ["semantic", "proximity", "condition", "freshness", "trust"]


def _w(name: str) -> np.ndarray:
    p = PRESETS[name]
    return np.array([getattr(p, f) for f in FEATURE_ORDER])


ARM_W = {a: _w(a) for a in ARMS}
STATIC_W = _w("balanced")

# Hidden user types: what each kind of person really cares about (rows sum to 1)
USER_TYPES = {
    "relevance": np.array([0.70, 0.10, 0.10, 0.05, 0.05]),
    "proximity": np.array([0.20, 0.60, 0.10, 0.05, 0.05]),
    "trust": np.array([0.20, 0.10, 0.10, 0.10, 0.50]),
}
TYPE_NAMES = list(USER_TYPES)

SEE_TOP = 3  # the user only looks at the first three results
CANDIDATES = 12


@dataclass
class Step:
    ctx: dict
    x: np.ndarray
    cands: np.ndarray  # CANDIDATES x 5 feature matrix
    w_user: np.ndarray
    u_complete: float  # shared random numbers => every policy faces the same luck
    n_useful: float
    n_speed: float


def _type_probs(ctx: dict) -> np.ndarray:
    """Context tells you something, not everything, about who is asking."""
    logit = {"relevance": 0.5, "proximity": 0.0, "trust": 0.0}
    if ctx["urgent"]:
        logit["proximity"] += 1.5
        logit["relevance"] -= 0.5
    if ctx["radius"] == "near":
        logit["proximity"] += 1.0
    if ctx["radius"] == "far":
        logit["relevance"] += 0.5
    if ctx["category"] == "study":
        logit["relevance"] += 1.0
    if ctx["category"] == "home":
        logit["trust"] += 0.8
    if ctx["time"] == "night":
        logit["trust"] += 0.5
    z = np.array([logit[t] for t in TYPE_NAMES])
    e = np.exp(z - z.max())
    return e / e.sum()


def _random_ctx(rng) -> dict:
    return {
        "urgent": bool(rng.random() < 0.3),
        "radius": str(rng.choice(["near", "mid", "far"], p=[0.35, 0.35, 0.30])),
        "time": str(rng.choice(["day", "evening", "night"], p=[0.5, 0.3, 0.2])),
        "type": str(rng.choice(["donate", "other", "any"], p=[0.4, 0.2, 0.4])),
        "category": str(rng.choice(["home", "study", "other"], p=[0.3, 0.3, 0.4])),
    }


def make_stream(n: int, seed: int) -> list[Step]:
    rng = np.random.default_rng(seed)
    steps = []
    for _ in range(n):
        ctx = _random_ctx(rng)
        utype = TYPE_NAMES[rng.choice(len(TYPE_NAMES), p=_type_probs(ctx))]
        w = np.clip(USER_TYPES[utype] + rng.normal(0, 0.04, 5), 0.01, None)
        cands = np.column_stack(
            [
                rng.beta(2, 2, CANDIDATES),  # semantic relevance
                rng.beta(1.2, 2.5, CANDIDATES),  # proximity
                rng.choice([1.0, 0.8, 0.5, 0.3], CANDIDATES, p=[0.1, 0.5, 0.3, 0.1]),  # condition
                rng.beta(2, 2, CANDIDATES),  # freshness
                rng.beta(1, 3, CANDIDATES),  # owner trust
            ]
        )
        steps.append(
            Step(ctx, encode(ctx), cands, w / w.sum(), rng.random(), rng.normal(0, 0.1), rng.normal(0, 0.1))
        )
    return steps


def outcome(step: Step, weights: np.ndarray) -> float:
    """Rank with `weights`, let the hidden user pick their favourite of the top results, return the 0..1 reward."""
    top = np.argsort(-(step.cands @ weights))[:SEE_TOP]
    util = step.cands[top] @ step.w_user  # the user's TRUE utility for what they were shown
    k = int(np.argmax(util))
    u, picked = float(util[k]), step.cands[top[k]]
    completed = step.u_complete < 1 / (1 + np.exp(-8 * (u - 0.55)))
    useful = int(np.clip(round(1 + 4 * (u + step.n_useful)), 1, 5))
    speed = float(np.clip(0.2 + 0.8 * picked[1] + step.n_speed, 0, 1))
    return reward_value(bool(completed), useful if completed else None, speed)


def run_policy(name: str, stream: list[Step], delay: int, seed: int, v: float) -> np.ndarray:
    rewards = np.zeros(len(stream))
    bandit = LinTS(ARMS, DIM, v=v, seed=seed) if name == "adaptive" else None
    rng = np.random.default_rng(seed + 1)
    pending: list[tuple[int, str, np.ndarray, float]] = []  # (due step, arm, x, reward): rewards arrive late
    for t, s in enumerate(stream):
        if name == "static":
            r = outcome(s, STATIC_W)
        elif name == "random":
            r = outcome(s, ARM_W[ARMS[rng.integers(3)]])
        elif name == "oracle":  # clairvoyant: tries every preset on this exact request, keeps the best
            r = max(outcome(s, ARM_W[a]) for a in ARMS)
        else:
            arm = bandit.choose(s.x)
            r = outcome(s, ARM_W[arm])
            pending.append((t + delay, arm, s.x, r))
        rewards[t] = r
        if bandit:
            while pending and pending[0][0] <= t:
                _, a, x, rr = pending.pop(0)
                bandit.update(a, x, rr)
    return rewards


POLICIES = ["static", "random", "adaptive", "oracle"]


def run_experiment(n_users: int = 1500, seeds: int = 5, delay: int = 20, v: float = 0.3) -> dict:
    per_seed = {p: [] for p in POLICIES}
    for seed in range(seeds):
        stream = make_stream(n_users, seed)
        for p in POLICIES:
            per_seed[p].append(run_policy(p, stream, delay, seed, v))
    arr = {p: np.array(per_seed[p]) for p in POLICIES}  # seeds x steps
    q = n_users * 3 // 4
    checkpoints = np.unique(np.linspace(n_users // 20, n_users, 20).astype(int))

    def stats(p):
        overall = arr[p].mean(axis=1)
        late = arr[p][:, q:].mean(axis=1)
        return {
            "mean_reward": float(overall.mean()),
            "std_across_seeds": float(overall.std()),
            "last_quarter_mean": float(late.mean()),
        }

    diff_all = arr["adaptive"].mean(axis=1) - arr["static"].mean(axis=1)
    diff_late = arr["adaptive"][:, q:].mean(axis=1) - arr["static"][:, q:].mean(axis=1)
    wins = int((diff_late > 0).sum())
    headroom = arr["oracle"].mean() - arr["static"].mean()
    if wins == seeds and diff_late.mean() > 0:
        verdict = (
            f"Adaptive beat static in the last quarter in all {seeds} seeds (mean +{diff_late.mean():.3f})."
        )
    elif wins >= 0.8 * seeds:
        verdict = f"Adaptive beat static in the last quarter in {wins} of {seeds} seeds (mean {diff_late.mean():+.3f}); weak evidence."
    else:
        verdict = (
            f"Adaptive did NOT clearly beat static: it won the last quarter in only {wins} of {seeds} seeds "
            f"(mean {diff_late.mean():+.3f}). Report this as is."
        )
    return {
        "synthetic": True,
        "disclaimer": "Simulated users with invented preferences. Not evidence about real users.",
        "config": {"n_users": n_users, "seeds": seeds, "reward_delay_steps": delay, "exploration_v": v},
        "policies": {p: stats(p) for p in POLICIES},
        "adaptive_minus_static": {
            "overall_mean": float(diff_all.mean()),
            "last_quarter_mean": float(diff_late.mean()),
            "seeds_adaptive_won_last_quarter": wins,
        },
        "oracle_headroom_over_static": float(headroom),
        "curves": {
            "steps": checkpoints.tolist(),
            **{
                p: [float(arr[p][:, :c].mean()) for c in checkpoints] for p in POLICIES
            },  # cumulative mean reward
        },
        "verdict": verdict,
    }
