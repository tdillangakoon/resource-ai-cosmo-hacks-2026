import pytest

from app.search.explain import build_reason
from app.search.ranking import (
    DEFAULT_WEIGHTS,
    PRESETS,
    haversine_km,
    proximity_score,
    relevance,
    total_score,
    trust_score,
)


def test_default_weights_sum_to_one():
    assert sum(vars(DEFAULT_WEIGHTS).values()) == pytest.approx(1.0)
    for w in PRESETS.values():
        assert sum(vars(w).values()) == pytest.approx(1.0)


def test_haversine_kandy_to_colombo():
    # roughly 94 km straight line
    assert haversine_km(7.2906, 80.6337, 6.9271, 79.8612) == pytest.approx(94, abs=5)
    assert haversine_km(7.0, 80.0, 7.0, 80.0) == 0


def test_proximity_decays_and_handles_unknown():
    assert proximity_score(0) == 1.0
    assert proximity_score(10) == pytest.approx(0.5)
    assert proximity_score(2) > proximity_score(20)
    assert proximity_score(None) == 0.5


def test_relevance_uses_whichever_signal_exists():
    assert relevance(None, None) == 0
    assert relevance(None, 0.4) == 0.4
    assert relevance(0.8, None) == 0.8
    assert relevance(1.0, 0.0) == pytest.approx(0.7)
    assert relevance(0.0, 1.0) == pytest.approx(0.3)  # keyword alone still contributes


def test_closer_item_wins_when_everything_else_equal():
    near = total_score(0.8, 1.0, "good", 5, 0)
    far = total_score(0.8, 30.0, "good", 5, 0)
    assert near > far


def test_better_condition_and_trust_help():
    assert total_score(0.8, 5, "new", 5, 0) > total_score(0.8, 5, "worn", 5, 0)
    assert total_score(0.8, 5, "good", 5, 5) > total_score(0.8, 5, "good", 5, 0)
    assert trust_score(100) == 1.0


def test_reason_only_contains_supplied_facts():
    r = build_reason(
        mode="hybrid",
        matched_semantic=True,
        matched_keyword=False,
        category="appliances",
        distance_km=2.14,
        condition="good",
        quantity_available=3,
        listing_type="donate",
    )
    assert r == "Matches your search by meaning (appliances), 2.1 km away, good condition, 3 available, free"
