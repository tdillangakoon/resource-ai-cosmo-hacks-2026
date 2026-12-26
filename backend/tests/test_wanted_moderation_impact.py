import uuid

import pytest

from app.core.config import get_settings
from app.core.constants import REFERENCE_PRICE_LKR
from app.db.models import Notification, WantedPost
from tests.helpers import API, approve, create_listing, make_platform_admin, new_community, seed_world, signup


def post_wanted(client, headers, text, **extra):
    r = client.post(f"{API}/wanted", headers=headers, json={"text": text, **extra})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture()
def loose_matching(monkeypatch):
    # the test embedder is bag-of-words, so similarities are lower than real embeddings'
    monkeypatch.setattr(get_settings(), "wanted_match_threshold", 0.3)


# ---------------- wanted posts ----------------
def test_wanted_post_is_embedded_and_listed(client, db):
    w = seed_world(client, db)
    p = post_wanted(client, w["other"], "I need a table fan for my room", category="appliances")
    assert p["posted_by"] == "Ravi" and p["is_mine"] is True
    db.expire_all()
    assert db.get(WantedPost, uuid.UUID(p["id"])).embedding is not None
    assert len(client.get(f"{API}/wanted", headers=w["owner"]).json()) == 1
    assert client.get(f"{API}/wanted", headers=w["owner"], params={"mine": True}).json() == []
    assert client.get(f"{API}/wanted").status_code == 401


def test_wanted_validation_and_membership(client, db):
    w = seed_world(client, db)
    stranger = signup(client, "Sunil Stranger")
    assert (
        client.post(
            f"{API}/wanted", headers=stranger, json={"text": "a fan", "community_id": w["community"]}
        ).status_code
        == 403
    )
    assert client.post(f"{API}/wanted", headers=w["other"], json={"text": "x"}).status_code == 422
    assert (
        client.post(
            f"{API}/wanted", headers=w["other"], json={"text": "a fan", "category": "nope"}
        ).status_code
        == 422
    )
    assert (
        client.post(f"{API}/wanted", headers=w["other"], json={"text": "a fan", "lat": 7.0}).status_code
        == 422
    )


def test_only_owner_closes_wanted_post(client, db):
    w = seed_world(client, db)
    p = post_wanted(client, w["other"], "I need a desk")
    assert client.delete(f"{API}/wanted/{p['id']}", headers=w["owner"]).status_code == 404
    assert client.delete(f"{API}/wanted/{p['id']}", headers=w["other"]).status_code == 204
    assert client.get(f"{API}/wanted", headers=w["other"]).json() == []


def test_approving_a_matching_listing_notifies_the_wanter(client, db, loose_matching):
    w = seed_world(client, db)
    post_wanted(client, w["other"], "table fan desk fan for my room", lat=7.29, lng=80.63)
    post_wanted(client, w["other"], "acoustic guitar for beginners")
    x = create_listing(client, w["owner"], w["community"], title="Table fan", description="Small desk fan")
    approve(client, w["admin"], x["id"])
    notes = client.get(f"{API}/notifications", headers=w["other"]).json()
    matches = [n for n in notes if n["type"] == "wanted_match"]
    assert len(matches) == 1  # the fan post matches; the guitar post does not
    assert matches[0]["payload"]["listing_id"] == x["id"] and matches[0]["payload"]["similarity"] >= 0.3
    # the owner of the listing is never notified about their own item
    assert not [
        n
        for n in client.get(f"{API}/notifications", headers=w["owner"]).json()
        if n["type"] == "wanted_match"
    ]


def test_wanted_match_respects_range_threshold_and_dedupes(client, db, loose_matching):
    from app.db.models import Listing
    from app.wanted.service import match_wanted

    w = seed_world(client, db)
    post_wanted(client, w["other"], "table fan desk fan", lat=6.9271, lng=79.8612)  # Colombo
    x = create_listing(
        client, w["owner"], w["community"], title="Table fan", description="desk fan"
    )  # Kandy, ~94 km
    approve(client, w["admin"], x["id"])
    assert db.query(Notification).filter_by(type="wanted_match").count() == 0  # out of the 25 km range
    db.expire_all()
    row = db.get(Listing, uuid.UUID(x["id"]))
    assert match_wanted(db, row, radius_km=500) == 1
    assert match_wanted(db, row, radius_km=500) == 0  # already notified
    assert match_wanted(db, row, threshold=0.99, radius_km=500) == 0  # too weak a match


def test_no_embedding_no_match_and_no_crash(client, db):
    from app.db.models import Listing
    from app.wanted.service import match_wanted

    w = seed_world(client, db)
    x = create_listing(client, w["owner"], w["community"])
    row = db.get(Listing, uuid.UUID(x["id"]))
    assert row.embedding is None and match_wanted(db, row) == 0


# ---------------- notifications ----------------
def test_notification_inbox(client, db):
    w = seed_world(client, db)
    create_listing(client, w["owner"], w["community"])
    inbox = client.get(f"{API}/notifications", headers=w["admin"]).json()
    assert (
        client.get(f"{API}/notifications/unread-count", headers=w["admin"]).json()["unread"]
        == len(inbox)
        >= 1
    )
    first = inbox[0]
    assert (
        client.post(f"{API}/notifications/{first['id']}/read", headers=w["owner"]).status_code == 404
    )  # not theirs
    assert client.post(f"{API}/notifications/{first['id']}/read", headers=w["admin"]).json()["read"] is True
    client.post(f"{API}/notifications/read-all", headers=w["admin"])
    assert client.get(f"{API}/notifications/unread-count", headers=w["admin"]).json()["unread"] == 0
    assert client.get(f"{API}/notifications", headers=w["admin"], params={"unread_only": True}).json() == []


# ---------------- reports ----------------
def listed_item(client, w, **over):
    x = create_listing(client, w["owner"], w["community"], **over)
    approve(client, w["admin"], x["id"])
    return x


def test_report_flow_dismiss_and_action(client, db):
    w = seed_world(client, db)
    a, b = listed_item(client, w, title="Fine item"), listed_item(client, w, title="Bad item")
    assert (
        client.post(
            f"{API}/listings/{a['id']}/report", headers=w["owner"], json={"reason": "mine"}
        ).status_code
        == 400
    )
    assert client.post(f"{API}/listings/{a['id']}/report", json={"reason": "spam"}).status_code == 401
    for x in (a, b):
        assert (
            client.post(
                f"{API}/listings/{x['id']}/report", headers=w["other"], json={"reason": "looks wrong"}
            ).status_code
            == 201
        )
    assert (
        client.post(
            f"{API}/listings/{a['id']}/report", headers=w["other"], json={"reason": "again"}
        ).status_code
        == 409
    )
    assert db.query(Notification).filter_by(type="listing_reported").count() == 2

    reports = client.get(
        f"{API}/admin/reports", headers=w["admin"]
    ).json()  # community admin sees own community
    assert {r["listing_title"] for r in reports} == {"Fine item", "Bad item"}
    assert client.get(f"{API}/admin/reports", headers=w["other"]).status_code == 403
    by_title = {r["listing_title"]: r["id"] for r in reports}
    assert (
        client.patch(
            f"{API}/admin/reports/{by_title['Fine item']}", headers=w["other"], json={"status": "dismissed"}
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"{API}/admin/reports/{by_title['Fine item']}", headers=w["admin"], json={"status": "dismissed"}
        ).json()["status"]
        == "dismissed"
    )
    done = client.patch(
        f"{API}/admin/reports/{by_title['Bad item']}", headers=w["admin"], json={"status": "actioned"}
    ).json()
    assert done["listing_status"] == "deactivated"
    assert client.get(f"{API}/listings/{b['id']}").status_code == 404
    assert client.get(f"{API}/listings/{a['id']}").status_code == 200
    assert (
        client.patch(
            f"{API}/admin/reports/{by_title['Bad item']}", headers=w["admin"], json={"status": "dismissed"}
        ).status_code
        == 409
    )
    assert db.query(Notification).filter_by(type="report_resolved").count() == 2
    assert client.get(f"{API}/admin/reports", headers=w["admin"]).json() == []


def test_platform_admin_sees_every_report_and_stats(client, db):
    w = seed_world(client, db)
    x = listed_item(client, w)
    client.post(f"{API}/listings/{x['id']}/report", headers=w["other"], json={"reason": "suspicious"})
    boss = signup(client, "Platform Boss", "boss@example.com")
    assert client.get(f"{API}/admin/stats", headers=boss).status_code == 403
    make_platform_admin(db, "boss@example.com")
    assert len(client.get(f"{API}/admin/reports", headers=boss).json()) == 1
    stats = client.get(f"{API}/admin/stats", headers=boss).json()
    assert stats["open_reports"] == 1 and stats["users"] == 4 and stats["listings_by_status"]["approved"] == 1
    assert stats["unverified_communities"] == 1


# ---------------- impact ----------------
def finish_exchange(client, w, listing_id, requester, quantity=1, would_have_bought=None, usefulness=4):
    ex = client.post(
        f"{API}/exchanges", headers=requester, json={"listing_id": listing_id, "quantity": quantity}
    ).json()
    for who, verb in ((w["owner"], "accept"), (w["owner"], "complete"), (requester, "complete")):
        assert client.post(f"{API}/exchanges/{ex['id']}/{verb}", headers=who).status_code == 200
    if would_have_bought is not None:
        client.post(
            f"{API}/exchanges/{ex['id']}/feedback",
            headers=requester,
            json={"usefulness": usefulness, "would_have_bought": would_have_bought},
        )
    return ex


def test_impact_numbers_are_counted_not_invented(client, db):
    w = seed_world(client, db)
    fan = listed_item(client, w, title="Fan", category="appliances", quantity=1)
    books = listed_item(client, w, title="Books", category="books", quantity=4)
    listed_item(client, w, title="Untouched", category="tools", quantity=5)  # approved but never exchanged
    finish_exchange(client, w, fan["id"], w["other"], 1, would_have_bought=True)
    finish_exchange(client, w, books["id"], w["other"], 3, would_have_bought=False)
    s = client.get(
        f"{API}/impact/summary", params={"community_id": w["community"]}
    ).json()  # public, no login
    assert s["items_reused"] == 4 and s["completed_exchanges"] == 2
    assert s["approved_quantity"] == 1 + 4 + 5 and s["reuse_rate"] == round(4 / 10, 4)
    assert s["purchases_avoided"] == 1  # only the fan: the books were "would not have bought"
    assert s["estimated_savings"] == {
        "amount": REFERENCE_PRICE_LKR["appliances"],
        "currency": "LKR",
        "is_estimate": True,
    }
    assert {c["category"]: c["items"] for c in s["by_category"]} == {"books": 3, "appliances": 1}
    assert sum(week["items"] for week in s["weekly"]) == 4
    assert s["members"] == 3 and s["active_listings"] == 2  # untouched + books (1 of 4 left)
    assert any("estimate" in n for n in s["notes"])
    assert not any("CO2" in n or "kg" in n for n in s["notes"])  # no carbon claims


def test_impact_without_feedback_claims_no_avoided_purchases(client, db):
    w = seed_world(client, db)
    x = listed_item(client, w)
    finish_exchange(client, w, x["id"], w["other"])  # no feedback left
    s = client.get(f"{API}/impact/summary").json()
    assert s["items_reused"] == 1 and s["purchases_avoided"] == 0 and s["estimated_savings"]["amount"] == 0
    assert s["scope"]["community"] is None


def test_impact_empty_and_unknown_community(client, db):
    s = client.get(f"{API}/impact/summary").json()
    assert s["items_reused"] == 0 and s["reuse_rate"] is None  # no divide-by-zero, no fake percentage
    assert client.get(f"{API}/impact/summary", params={"community_id": str(uuid.uuid4())}).status_code == 404


def test_impact_scopes_to_the_community(client, db):
    w = seed_world(client, db)
    x = listed_item(client, w)
    finish_exchange(client, w, x["id"], w["other"], would_have_bought=True)
    other_admin = signup(client, "Elsewhere Admin")
    c2 = new_community(client, other_admin, name="Elsewhere", type_="area")
    assert client.get(f"{API}/impact/summary", params={"community_id": c2["id"]}).json()["items_reused"] == 0
    assert client.get(f"{API}/impact/summary").json()["items_reused"] == 1
