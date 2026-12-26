import uuid

import pytest

from app.db.models import AuditLog, Feedback, Listing, Notification
from tests.helpers import API, approve, create_listing, join_and_approve, seed_world, signup


def request_item(client, headers, listing_id, quantity=1, **extra):
    return client.post(
        f"{API}/exchanges", headers=headers, json={"listing_id": listing_id, "quantity": quantity, **extra}
    )


def act(client, headers, exchange_id, verb):
    return client.post(f"{API}/exchanges/{exchange_id}/{verb}", headers=headers)


def stock(db, listing_id):
    db.expire_all()
    x = db.get(Listing, uuid.UUID(listing_id))
    return x.quantity_available, x.status.value


@pytest.fixture()
def shop(client, db):
    w = seed_world(client, db)
    client.patch(f"{API}/users/me", headers=w["owner"], json={"phone": "0771111111"})
    client.patch(f"{API}/users/me", headers=w["other"], json={"phone": "0772222222"})
    x = create_listing(client, w["owner"], w["community"], quantity=1)
    approve(client, w["admin"], x["id"])
    w["listing"] = x["id"]
    return w


def test_full_happy_path_with_contact_reveal_and_listing_status(client, db, shop):
    r = request_item(client, shop["other"], shop["listing"], message="Could I pick up on Friday?")
    assert r.status_code == 201
    ex = r.json()
    assert ex["status"] == "pending" and ex["my_role"] == "requester" and ex["contact"] is None
    # owner sees it too, still without contact details
    seen_by_owner = client.get(f"{API}/exchanges/{ex['id']}", headers=shop["owner"]).json()
    assert seen_by_owner["my_role"] == "owner" and seen_by_owner["contact"] is None
    assert db.query(Notification).filter_by(type="exchange_requested").count() == 1
    assert stock(db, shop["listing"]) == (1, "approved")  # requesting does not reserve

    acc = act(client, shop["owner"], ex["id"], "accept").json()
    assert acc["status"] == "accepted"
    assert acc["contact"] == {"name": "Ravi Requester", "phone": "0772222222", "email": "ravi@example.com"}
    req_view = client.get(f"{API}/exchanges/{ex['id']}", headers=shop["other"]).json()
    assert req_view["contact"]["phone"] == "0771111111"  # the requester now sees the owner's phone
    assert stock(db, shop["listing"]) == (0, "reserved")
    assert client.get(f"{API}/listings").json() == []  # reserved items leave public browse

    one = act(client, shop["other"], ex["id"], "complete").json()
    assert one["status"] == "accepted" and one["requester_confirmed"] and not one["owner_confirmed"]
    assert db.query(Notification).filter_by(type="exchange_confirm_needed").count() == 1
    done = act(client, shop["owner"], ex["id"], "complete").json()
    assert done["status"] == "completed" and done["completed_at"]
    assert stock(db, shop["listing"]) == (0, "completed")
    # the trust badge now shows one completed exchange
    assert (
        client.get(f"{API}/listings/{shop['listing']}", headers=shop["owner"]).json()["owner"][
            "completed_exchanges"
        ]
        == 1
    )

    fb = client.post(
        f"{API}/exchanges/{ex['id']}/feedback",
        headers=shop["other"],
        json={"usefulness": 5, "would_have_bought": True},
    )
    assert fb.status_code == 201 and fb.json()["feedback_given"] is True
    actions = [
        a.action for a in db.query(AuditLog).filter_by(entity_type="exchange").order_by(AuditLog.created_at)
    ]
    assert actions == ["requested", "accepted", "completed"]  # approvals and status changes are auditable


def test_request_rules(client, db, shop):
    assert request_item(client, shop["owner"], shop["listing"]).status_code == 400  # own item
    assert (
        request_item(client, shop["other"], shop["listing"], quantity=2).status_code == 409
    )  # more than available
    assert request_item(client, shop["other"], str(uuid.uuid4())).status_code == 404
    assert request_item(client, {}, shop["listing"]).status_code == 401
    pending = create_listing(client, shop["owner"], shop["community"], title="Not yet approved")
    assert request_item(client, shop["other"], pending["id"]).status_code == 404
    assert request_item(client, shop["other"], shop["listing"]).status_code == 201
    assert request_item(client, shop["other"], shop["listing"]).status_code == 409  # duplicate open request


def test_anyone_logged_in_can_request_across_communities(client, db, shop):
    """Approved listings are global (spec): a user outside the community may still ask."""
    outsider = signup(client, "Sunil Stranger")
    assert request_item(client, outsider, shop["listing"]).status_code == 201


def test_only_owner_decides_and_strangers_see_nothing(client, db, shop):
    ex = request_item(client, shop["other"], shop["listing"]).json()
    stranger = signup(client, "Sunil Stranger")
    assert act(client, shop["other"], ex["id"], "accept").status_code == 403  # requester cannot self-accept
    assert act(client, shop["other"], ex["id"], "reject").status_code == 403
    assert act(client, stranger, ex["id"], "accept").status_code == 404
    assert client.get(f"{API}/exchanges/{ex['id']}", headers=stranger).status_code == 404
    assert act(client, stranger, ex["id"], "complete").status_code == 404
    assert act(client, shop["owner"], ex["id"], "accept").status_code == 200
    assert act(client, shop["owner"], ex["id"], "accept").status_code == 409  # not pending any more
    assert act(client, shop["owner"], ex["id"], "reject").status_code == 409


def test_reject_notifies_and_keeps_stock(client, db, shop):
    ex = request_item(client, shop["other"], shop["listing"]).json()
    r = act(client, shop["owner"], ex["id"], "reject").json()
    assert r["status"] == "rejected" and r["contact"] is None
    assert stock(db, shop["listing"]) == (1, "approved")
    assert db.query(Notification).filter_by(type="exchange_rejected").count() == 1


def test_stock_is_checked_at_accept_time(client, db, shop):
    # 2 units; Ravi asks for 1, Sunil asks for 2 (both valid while 2 are free)
    big = create_listing(client, shop["owner"], shop["community"], title="Two chairs", quantity=2)
    approve(client, shop["admin"], big["id"])
    sunil = signup(client, "Sunil Stranger")
    a = request_item(client, shop["other"], big["id"], 1).json()
    b = request_item(client, sunil, big["id"], 2).json()
    assert act(client, shop["owner"], a["id"], "accept").status_code == 200
    assert stock(db, big["id"]) == (1, "approved")  # partly reserved, still public
    assert big["id"] in [x["id"] for x in client.get(f"{API}/listings").json()]
    late = act(client, shop["owner"], b["id"], "accept")
    assert late.status_code == 409 and "stock" in late.json()["detail"]
    assert client.get(f"{API}/exchanges/{b['id']}", headers=sunil).json()["status"] == "pending"  # unchanged
    assert stock(db, big["id"]) == (1, "approved")  # failed accept changed nothing


def test_cancel_releases_stock_and_relists(client, db, shop):
    ex = request_item(client, shop["other"], shop["listing"]).json()
    act(client, shop["owner"], ex["id"], "accept")
    assert stock(db, shop["listing"]) == (0, "reserved")
    r = act(client, shop["other"], ex["id"], "cancel").json()
    assert r["status"] == "cancelled" and r["contact"] is None
    assert stock(db, shop["listing"]) == (1, "approved")  # back on the public list
    assert len(client.get(f"{API}/listings").json()) == 1
    assert act(client, shop["other"], ex["id"], "cancel").status_code == 409
    # an owner can cancel an accepted exchange too, but rejects a pending one
    ex2 = request_item(client, shop["other"], shop["listing"]).json()
    assert act(client, shop["owner"], ex2["id"], "cancel").status_code == 400
    act(client, shop["owner"], ex2["id"], "accept")
    assert act(client, shop["owner"], ex2["id"], "cancel").status_code == 200
    assert stock(db, shop["listing"]) == (1, "approved")


def test_cannot_complete_unless_accepted(client, db, shop):
    ex = request_item(client, shop["other"], shop["listing"]).json()
    assert act(client, shop["other"], ex["id"], "complete").status_code == 409


def test_feedback_rules(client, db, shop):
    ex = request_item(client, shop["other"], shop["listing"]).json()
    url = f"{API}/exchanges/{ex['id']}/feedback"
    body = {"usefulness": 4, "would_have_bought": False}
    assert client.post(url, headers=shop["other"], json=body).status_code == 409  # not completed yet
    act(client, shop["owner"], ex["id"], "accept")
    act(client, shop["owner"], ex["id"], "complete")
    act(client, shop["other"], ex["id"], "complete")
    assert client.post(url, headers=shop["owner"], json=body).status_code == 403  # only the recipient
    assert client.post(url, headers=shop["other"], json={"usefulness": 9}).status_code == 422
    assert client.post(url, headers=shop["other"], json=body).status_code == 201
    assert client.post(url, headers=shop["other"], json=body).status_code == 409  # once
    assert db.query(Feedback).count() == 1


def test_my_exchanges_filters(client, db, shop):
    ex = request_item(client, shop["other"], shop["listing"]).json()
    assert [
        e["id"]
        for e in client.get(f"{API}/exchanges", headers=shop["other"], params={"role": "requester"}).json()
    ] == [ex["id"]]
    assert client.get(f"{API}/exchanges", headers=shop["other"], params={"role": "owner"}).json() == []
    assert len(client.get(f"{API}/exchanges", headers=shop["owner"]).json()) == 1
    assert client.get(f"{API}/exchanges", headers=shop["owner"], params={"status": "accepted"}).json() == []
    assert client.get(f"{API}/exchanges").status_code == 401


def test_deactivation_rules_with_open_exchanges(client, db, shop):
    ex = request_item(client, shop["other"], shop["listing"]).json()
    # pending requests are cancelled automatically when the owner removes the listing
    assert client.delete(f"{API}/listings/{shop['listing']}", headers=shop["owner"]).status_code == 204
    assert client.get(f"{API}/exchanges/{ex['id']}", headers=shop["other"]).json()["status"] == "cancelled"
    # an accepted exchange blocks the owner, but an admin can force-remove it
    y = create_listing(client, shop["owner"], shop["community"], title="Second item")
    approve(client, shop["admin"], y["id"])
    ex2 = request_item(client, shop["other"], y["id"]).json()
    act(client, shop["owner"], ex2["id"], "accept")
    assert client.delete(f"{API}/listings/{y['id']}", headers=shop["owner"]).status_code == 409
    assert client.delete(f"{API}/listings/{y['id']}", headers=shop["admin"]).status_code == 204
    assert client.get(f"{API}/exchanges/{ex2['id']}", headers=shop["other"]).json()["status"] == "cancelled"
    # and the requester can still open the (now removed) listing they had a request on
    assert client.get(f"{API}/listings/{y['id']}", headers=shop["other"]).status_code == 200
    assert client.get(f"{API}/listings/{y['id']}").status_code == 404


def test_member_of_other_community_cannot_use_admin_removal(client, db, shop):
    other_admin = signup(client, "Other Admin")
    from tests.helpers import new_community

    new_community(client, other_admin, name="Elsewhere", type_="area")
    assert client.delete(f"{API}/listings/{shop['listing']}", headers=other_admin).status_code == 404
    _ = join_and_approve  # helper kept imported for readability of the scenario above
