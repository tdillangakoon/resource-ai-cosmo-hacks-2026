"""Search integration tests: need Postgres + pgvector (TEST_DATABASE_URL). Skipped otherwise."""

import uuid

import pytest

from app.ai.embeddings import embed_query, listing_text
from app.db.models import (
    Community,
    CommunityType,
    ExchangeRequest,
    ExchangeStatus,
    Listing,
    ListingStatus,
    ListingType,
    User,
)
from app.search.service import hybrid_search
from tests.fakes import FakeClient, fake_vector

KANDY = (7.2906, 80.6337)
COLOMBO = (6.9271, 79.8612)


@pytest.fixture()
def world(pg_db):
    db = pg_db
    owner, other = (
        User(email="o@x.com", password_hash="h", full_name="O"),
        User(email="p@x.com", password_hash="h", full_name="P"),
    )
    comm = Community(name="Kandy University", type=CommunityType.university)
    db.add_all([owner, other, comm])
    db.flush()

    def add(
        title, desc, cat="appliances", loc=KANDY, status=ListingStatus.approved, qty=1, who=owner, embed=True
    ):
        item = Listing(
            owner_id=who.id,
            community_id=comm.id,
            title=title,
            description=desc,
            category=cat,
            listing_type=ListingType.donate,
            quantity_total=qty,
            quantity_available=qty,
            lat=loc[0],
            lng=loc[1],
            status=status,
            embedding=fake_vector(listing_text(title, desc, cat)) if embed else None,
        )
        db.add(item)
        db.flush()
        return item

    return db, owner, other, add


def run(db, q, client=None, **kw):
    client = client or FakeClient()
    return hybrid_search(db, query=q, query_vec=embed_query(client, q), **kw)


def titles(hits):
    return [h.listing.title for h in hits]


def test_hard_filters_only_approved_and_in_stock(world):
    db, owner, _, add = world
    add("Table fan approved", "cool fan")
    add("Table fan pending", "cool fan", status=ListingStatus.pending)
    add("Table fan rejected", "cool fan", status=ListingStatus.rejected)
    add("Table fan out of stock", "cool fan").quantity_available = 0
    db.flush()
    _, hits = run(db, "table fan")
    assert titles(hits) == ["Table fan approved"]


def test_owner_never_sees_own_items(world):
    db, owner, other, add = world
    add("Table fan mine", "fan", who=owner)
    add("Table fan theirs", "fan", who=other)
    _, hits = run(db, "table fan", exclude_owner_id=owner.id)
    assert titles(hits) == ["Table fan theirs"]


def test_radius_filter_and_distance_reported(world):
    db, _, _, add = world
    add("Fan in Kandy", "fan", loc=KANDY)
    add("Fan in Colombo", "fan", loc=COLOMBO)
    _, near = run(db, "fan", lat=KANDY[0], lng=KANDY[1], radius_km=15)
    assert titles(near) == ["Fan in Kandy"] and near[0].distance_km == 0
    _, anywhere = run(db, "fan", lat=KANDY[0], lng=KANDY[1])
    assert titles(anywhere) == ["Fan in Kandy", "Fan in Colombo"]  # nearest first when otherwise equal
    assert 85 < anywhere[1].distance_km < 105


def test_keyword_match_works_without_embedding(world):
    db, _, _, add = world
    add("LCD projector", "for presentations", cat="electronics", embed=False)
    add("Guitar", "acoustic", cat="music", embed=False)
    mode, hits = hybrid_search(db, query="projector for my talk", query_vec=None)
    assert mode == "keyword"
    assert titles(hits) == ["LCD projector"]
    assert "keywords" in hits[0].reason


def test_ai_outage_falls_back_to_keyword_mode(world):
    db, _, _, add = world
    add("Rice cooker", "1.8 litre rice cooker", cat="kitchen")
    mode, hits = run(db, "rice cooker", client=FakeClient(fail=True))
    assert mode == "keyword" and titles(hits) == ["Rice cooker"]


def test_hybrid_mode_and_semantic_match(world):
    db, _, _, add = world
    add("Rice cooker", "1.8 litre rice cooker kitchen", cat="kitchen")
    add("Guitar", "acoustic beginner guitar", cat="music")
    mode, hits = run(db, "rice cooker")
    assert mode == "hybrid"
    assert titles(hits)[0] == "Rice cooker"
    assert hits[0].reason.startswith("Matches your search by meaning and keywords")


def test_category_filter_and_browse_mode(world):
    db, _, _, add = world
    add("Rice cooker", "kitchen item", cat="kitchen")
    add("Guitar", "music item", cat="music")
    _, only_music = run(db, "item", category="music")
    assert titles(only_music) == ["Guitar"]
    mode, browse = run(db, "")
    assert mode == "browse" and len(browse) == 2


def test_trusted_owner_ranks_higher_all_else_equal(world):
    db, owner, other, add = world
    a = add("Desk lamp A", "lamp", who=owner)
    b = add("Desk lamp B", "lamp", who=other)
    for _ in range(5):  # owner has completed exchanges, other has none
        done = add("Past item", "old", who=owner, status=ListingStatus.completed)
        db.add(
            ExchangeRequest(
                listing_id=done.id, requester_id=other.id, quantity=1, status=ExchangeStatus.completed
            )
        )
    db.flush()
    _, hits = run(db, "desk lamp")
    assert titles(hits)[:2] == ["Desk lamp A", "Desk lamp B"] and a.id != b.id


def test_search_endpoint_hides_exact_coordinates(world):
    from fastapi.testclient import TestClient

    from app.ai.client import get_ai_client
    from app.db.session import get_db
    from app.main import app

    db, _, _, add = world
    add("Table fan", "fan")
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_ai_client] = lambda: FakeClient()
    try:
        r = TestClient(app).get(
            "/api/v1/search", params={"q": "table fan", "lat": KANDY[0], "lng": KANDY[1], "radius": 10}
        )
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "hybrid" and body["results"][0]["community"] == "Kandy University"
    assert "lat" not in r.text and "lng" not in r.text
    uuid.UUID(body["results"][0]["listing_id"])


def test_adaptive_search_logs_a_decision_only_when_enabled(world, monkeypatch):
    from fastapi.testclient import TestClient

    from app.ai.client import get_ai_client
    from app.core.config import get_settings
    from app.db.models import BanditDecision
    from app.db.session import get_db
    from app.main import app

    db, _, _, add = world
    add("Table fan", "fan")
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_ai_client] = lambda: FakeClient()
    try:
        http = TestClient(app)
        off = http.get("/api/v1/search", params={"q": "table fan"}).json()
        assert off["strategy"] == "balanced" and off["decision_id"] is None
        assert db.query(BanditDecision).count() == 0
        monkeypatch.setattr(get_settings(), "adaptive_ranking", True)
        on = http.get("/api/v1/search", params={"q": "table fan", "urgent": True}).json()
        assert on["strategy"] in {"semantic_heavy", "distance_heavy", "trust_history_heavy"}
        assert db.query(BanditDecision).count() == 1 and on["decision_id"]
        browse = http.get("/api/v1/search").json()  # no query: never adapts
        assert browse["strategy"] == "balanced" and db.query(BanditDecision).count() == 1
        assert on["results"][0]["title"] == "Table fan"  # hard filters and results are unaffected
    finally:
        app.dependency_overrides.clear()
