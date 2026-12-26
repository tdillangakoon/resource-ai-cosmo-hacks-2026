import uuid
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from app.db.models import BanditDecision, RewardEvent
from app.learning.bandit import LinTS
from app.learning.context import DIM, build_context, encode
from app.learning.service import build_policy, choose_arm, reward_value, speed_score
from app.learning.simulator import run_experiment
from app.main import app
from tests.helpers import API, approve, create_listing, make_platform_admin, seed_world, signup


# ---------------- reward maths (spec: 0.5 completion + 0.3 usefulness + 0.2 speed) ----------------
def test_reward_formula():
    assert reward_value(False, None, 1.0) == 0.0  # nothing completed: no credit for speed or usefulness
    assert reward_value(True, 5, 1.0) == 1.0
    assert reward_value(True, 1, 0.0) == 0.5  # completed but useless and slow: completion only
    assert reward_value(True, 3, 0.5) == pytest.approx(0.5 + 0.3 * 0.5 + 0.2 * 0.5)
    assert reward_value(True, None, 1.0) == 0.7  # no feedback yet counts as no usefulness credit


def test_speed_decays_over_two_weeks():
    t0 = datetime(2026, 12, 1, tzinfo=UTC)
    assert speed_score(t0, t0 + timedelta(hours=5)) > 0.95
    assert speed_score(t0, t0 + timedelta(days=7)) == pytest.approx(0.5)
    assert speed_score(t0, t0 + timedelta(days=30)) == 0.0


def test_context_uses_colombo_time_and_encodes_to_fixed_width():
    # 03:00 UTC is 08:30 in Colombo: daytime, not night
    ctx = build_context(
        urgent=True,
        radius_km=3,
        listing_type="donate",
        category="appliances",
        now=datetime(2026, 12, 20, 3, 0, tzinfo=UTC),
    )
    assert ctx == {"urgent": True, "radius": "near", "time": "day", "type": "donate", "category": "home"}
    x = encode(ctx)
    assert x.shape == (DIM,) and x[0] == 1.0 and x[1] == 1.0
    anywhere = build_context(
        urgent=False,
        radius_km=None,
        listing_type=None,
        category=None,
        now=datetime(2026, 12, 20, 20, 0, tzinfo=UTC),
    )
    assert anywhere["radius"] == "far" and anywhere["type"] == "any" and anywhere["category"] == "other"


# ---------------- the bandit itself ----------------
def test_bandit_learns_a_context_dependent_best_arm():
    rng = np.random.default_rng(0)
    bandit = LinTS(["a", "b", "c"], 2, v=0.3, seed=1)
    hits = []
    for _ in range(600):
        flag = int(rng.random() < 0.5)
        x = np.array([1.0, flag])
        best = "a" if flag else "b"
        arm = bandit.choose(x)
        bandit.update(arm, x, float(np.clip((0.8 if arm == best else 0.2) + rng.normal(0, 0.1), 0, 1)))
        hits.append(arm == best)
    assert np.mean(hits[-200:]) > 0.9  # it really does learn when there is something to learn


def test_propensities_are_a_distribution_and_start_uniform():
    b = LinTS(["a", "b", "c"], 3, seed=0)
    p = b.propensities(np.array([1.0, 0.0, 1.0]), draws=600)
    assert sum(p.values()) == pytest.approx(1.0)
    assert all(0.2 < v < 0.5 for v in p.values())  # no data yet: roughly a three-way split


# ---------------- simulator ----------------
def test_simulator_is_deterministic_and_labelled_synthetic():
    a = run_experiment(n_users=300, seeds=2, delay=5)
    b = run_experiment(n_users=300, seeds=2, delay=5)
    assert a["policies"] == b["policies"]
    assert a["synthetic"] is True and "invented" in a["disclaimer"]
    assert (
        a["policies"]["oracle"]["mean_reward"] >= a["policies"]["random"]["mean_reward"]
    )  # sanity: upper bound
    assert set(a["curves"]) == {"steps", "static", "random", "adaptive", "oracle"}


def test_verdict_never_claims_a_win_the_numbers_do_not_support():
    for users in (300, 800):
        r = run_experiment(n_users=users, seeds=5, delay=10)
        wins = r["adaptive_minus_static"]["seeds_adaptive_won_last_quarter"]
        if r["verdict"].startswith("Adaptive beat"):
            assert wins >= 4 and r["adaptive_minus_static"]["last_quarter_mean"] > 0
        if wins < 4:
            assert "NOT clearly beat" in r["verdict"]


# ---------------- decisions, rewards and replay (DB) ----------------
def make_decision(db, **ctx):
    full = {"urgent": False, "radius": "far", "time": "night", "type": "any", "category": "other", **ctx}
    arm, decision_id = choose_arm(db, full)
    db.commit()
    return arm, decision_id


@pytest.fixture()
def shop(client, db):
    w = seed_world(client, db)
    x = create_listing(client, w["owner"], w["community"], quantity=3)
    approve(client, w["admin"], x["id"])
    w["listing"] = x["id"]
    return w


def request_with(client, headers, listing_id, decision_id):
    r = client.post(
        f"{API}/exchanges", headers=headers, json={"listing_id": listing_id, "decision_id": str(decision_id)}
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def act(client, headers, ex, verb):
    return client.post(f"{API}/exchanges/{ex}/{verb}", headers=headers)


def test_decision_is_logged_with_context_propensity_and_model_version(db):
    arm, did = make_decision(db, urgent=True)
    d = db.get(BanditDecision, did)
    assert d.strategy_chosen == arm and 0 < d.propensity <= 1 and d.model_version_id is not None
    assert d.request_context["raw"]["urgent"] is True and len(d.request_context["features"]) == DIM


def test_completed_exchange_with_feedback_rewards_the_decision(client, db, shop):
    _, did = make_decision(db)
    ex = request_with(client, shop["other"], shop["listing"], did)
    act(client, shop["owner"], ex, "accept")
    act(client, shop["owner"], ex, "complete")
    act(client, shop["other"], ex, "complete")
    assert db.query(RewardEvent).count() == 0  # completed, but usefulness unknown: no reward yet
    client.post(f"{API}/exchanges/{ex}/feedback", headers=shop["other"], json={"usefulness": 5})
    rewards = db.query(RewardEvent).all()
    assert len(rewards) == 1 and rewards[0].outcome_type == "completed" and rewards[0].reward_value > 0.99


def test_rejection_and_cancellation_are_zero_reward_and_only_once(client, db, shop):
    _, d1 = make_decision(db)
    _, d2 = make_decision(db)
    e1 = request_with(client, shop["other"], shop["listing"], d1)
    act(client, shop["owner"], e1, "reject")
    stranger = signup(client, "Sunil Stranger")
    e2 = request_with(client, stranger, shop["listing"], d2)
    act(client, shop["owner"], e2, "accept")
    act(client, stranger, e2, "cancel")
    act(client, stranger, e2, "cancel")  # repeat is a 409 and must not add a second reward
    got = {r.decision_id: (r.reward_value, r.outcome_type) for r in db.query(RewardEvent).all()}
    assert got == {d1: (0.0, "rejected"), d2: (0.0, "cancelled")}


def test_unknown_decision_id_is_ignored_and_requests_without_one_never_reward(client, db, shop):
    r = client.post(
        f"{API}/exchanges",
        headers=shop["other"],
        json={"listing_id": shop["listing"], "decision_id": str(uuid.uuid4())},
    )
    assert r.status_code == 201
    act(client, shop["owner"], r.json()["id"], "reject")
    assert db.query(RewardEvent).count() == 0


def test_policy_replay_learns_from_logged_outcomes(db):
    # two arms get logged for the same context; one earns 0.9 each time, the other 0.1
    ctx = {"urgent": True, "radius": "near", "time": "day", "type": "any", "category": "other"}
    x = encode(ctx)
    for arm, reward in [("distance_heavy", 0.9)] * 12 + [("semantic_heavy", 0.1)] * 12:
        d = BanditDecision(
            request_context={"raw": ctx, "features": x.tolist(), "dim": DIM},
            strategy_chosen=arm,
            propensity=0.33,
        )
        db.add(d)
        db.flush()
        db.add(RewardEvent(decision_id=d.id, reward_value=reward, outcome_type="completed"))
    db.commit()
    p = build_policy(db)
    assert p.n["distance_heavy"] == 12 and p.n["semantic_heavy"] == 12 and p.n["trust_history_heavy"] == 0
    assert p.expected_reward("distance_heavy", x) > p.expected_reward("semantic_heavy", x) + 0.3


def test_old_feature_layouts_are_skipped_not_crashed(db):
    d = BanditDecision(
        request_context={"raw": {}, "features": [1, 0, 1], "dim": 3},
        strategy_chosen="distance_heavy",
        propensity=0.3,
    )
    db.add(d)
    db.flush()
    db.add(RewardEvent(decision_id=d.id, reward_value=1.0, outcome_type="completed"))
    db.commit()
    assert sum(build_policy(db).n.values()) == 0


# ---------------- endpoints ----------------
@pytest.fixture()
def boss(client, db):
    h = signup(client, "Platform Boss", "boss@example.com")
    make_platform_admin(db, "boss@example.com")
    return h


def test_learning_endpoints_are_admin_only(client, boss):
    member = signup(client, "Ravi Requester")
    for method, path in [
        ("get", "/learning/metrics"),
        ("get", "/learning/policy"),
        ("post", "/learning/simulate"),
    ]:
        assert getattr(client, method)(f"{API}{path}").status_code == 401
        assert getattr(client, method)(f"{API}{path}", headers=member).status_code == 403
        assert getattr(client, method)(f"{API}{path}", headers=boss).status_code == 200


def test_metrics_report_pending_outcomes_and_caveat(client, db, shop, boss):
    _, did = make_decision(db)
    make_decision(db)  # a decision nobody acted on
    request_with(client, shop["other"], shop["listing"], did)
    m = client.get(f"{API}/learning/metrics", headers=boss).json()
    assert (
        m["decisions_total"] == 2
        and m["decisions_with_a_request"] == 1
        and m["decisions_without_a_request"] == 1
    )
    assert m["rewards_recorded"] == 0 and m["outcomes_pending"] == 1 and m["enabled"] is False
    assert "small" in m["caveat"] and m["model_version"].startswith("linear_thompson_sampling")


def test_policy_endpoint_lists_presets_and_static_baseline(client, boss):
    p = client.get(f"{API}/learning/policy", headers=boss).json()
    assert set(p["arms"]) == {"semantic_heavy", "distance_heavy", "trust_history_heavy"}
    assert p["static_baseline_weights"]["semantic"] == 0.45 and p["enabled"] is False
    assert set(p["arms"]["distance_heavy"]["expected_reward_by_context"]) >= {"default", "urgent_nearby"}


def test_simulate_endpoint_validates_and_labels_results(client, boss):
    assert client.post(f"{API}/learning/simulate", headers=boss, json={"n_users": 50}).status_code == 422
    r = client.post(f"{API}/learning/simulate", headers=boss, json={"n_users": 300, "seeds": 2}).json()
    assert r["synthetic"] is True and "verdict" in r


def test_no_endpoint_lets_users_submit_rewards():
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            if method != "get":
                assert (
                    "reward" not in path.lower()
                ), f"{method} {path} must not exist (spec: users never submit rewards)"
    assert not [p for p in app.openapi()["paths"] if p.startswith("/api/v1/learning") and "reward" in p]
