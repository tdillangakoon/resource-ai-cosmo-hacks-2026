import io
import uuid

import httpx
from PIL import Image

from app.core.storage import CloudinaryStorage
from app.db.models import AuditLog, ExchangeRequest, ExchangeStatus, Listing, Notification
from tests.helpers import API, approve, create_listing, jpeg_bytes, seed_world, signup


def test_must_be_approved_member_to_list(client, db):
    w = seed_world(client, db)
    outsider = signup(client, "Sunil Stranger")
    r = client.post(
        f"{API}/listings",
        headers=outsider,
        json={
            "community_id": w["community"],
            "title": "Fan",
            "category": "appliances",
            "listing_type": "donate",
        },
    )
    assert r.status_code == 403
    assert client.post(f"{API}/listings", json={}).status_code == 401


def test_new_listing_is_pending_and_hidden_from_public(client, db):
    w = seed_world(client, db)
    x = create_listing(client, w["owner"], w["community"])
    assert x["status"] == "pending" and x["is_owner"] is True
    assert client.get(f"{API}/listings").json() == []  # not in public browse
    assert client.get(f"{API}/listings/{x['id']}").status_code == 404  # anonymous
    assert client.get(f"{API}/listings/{x['id']}", headers=w["other"]).status_code == 404  # other member
    assert client.get(f"{API}/listings/{x['id']}", headers=w["owner"]).status_code == 200
    assert client.get(f"{API}/listings/{x['id']}", headers=w["admin"]).status_code == 200
    # admin was told, and it is in the approval queue
    assert db.query(Notification).filter_by(type="listing_pending").count() == 1
    queue = client.get(f"{API}/communities/{w['community']}/listings", headers=w["admin"]).json()
    assert [q["id"] for q in queue] == [x["id"]]
    assert client.get(f"{API}/communities/{w['community']}/listings", headers=w["owner"]).status_code == 403


def test_approval_publishes_embeds_and_audits(client, db):
    w = seed_world(client, db)
    x = create_listing(client, w["owner"], w["community"])
    approve(client, w["admin"], x["id"])
    pub = client.get(f"{API}/listings/{x['id']}").json()  # anonymous now works
    assert pub["status"] == "approved" and pub["community"]["name"] == "Kandy University"
    assert pub["location"] is None and pub["owner"]["name"] == "Olivia O."
    db.expire_all()
    row = db.get(Listing, uuid.UUID(x["id"]))
    assert row.embedding is not None  # background task embedded it (FakeClient)
    assert row.approved_by is not None and row.approved_at is not None
    actions = [a.action for a in db.query(AuditLog).filter_by(entity_id=row.id)]
    assert actions == ["created", "approved"]
    assert db.query(Notification).filter_by(type="listing_approved").count() == 1


def test_embedding_failure_does_not_block_approval(client, db):
    from app.ai.client import get_ai_client
    from app.main import app
    from tests.fakes import FakeClient

    w = seed_world(client, db)
    x = create_listing(client, w["owner"], w["community"])
    app.dependency_overrides[get_ai_client] = lambda: FakeClient(fail=True)
    approve(client, w["admin"], x["id"])
    db.expire_all()
    row = db.get(Listing, uuid.UUID(x["id"]))
    assert row.status.value == "approved" and row.embedding is None  # backfill script will retry


def test_only_admin_approves_and_only_pending(client, db):
    w = seed_world(client, db)
    x = create_listing(client, w["owner"], w["community"])
    for h in (w["owner"], w["other"]):
        assert (
            client.patch(
                f"{API}/listings/{x['id']}/approval", headers=h, json={"status": "approved"}
            ).status_code
            == 403
        )
    approve(client, w["admin"], x["id"])
    again = client.patch(
        f"{API}/listings/{x['id']}/approval", headers=w["admin"], json={"status": "approved"}
    )
    assert again.status_code == 409


def test_rejection_note_visible_to_owner_only_then_resubmit(client, db):
    w = seed_world(client, db)
    x = create_listing(client, w["owner"], w["community"])
    approve(client, w["admin"], x["id"], status="rejected", note="Add a clearer title")
    mine = client.get(f"{API}/listings/{x['id']}", headers=w["owner"]).json()
    assert mine["status"] == "rejected" and mine["review_note"] == "Add a clearer title"
    assert client.get(f"{API}/listings/{x['id']}").status_code == 404
    r = client.patch(f"{API}/listings/{x['id']}", headers=w["owner"], json={"title": "Table fan, 3 speeds"})
    assert r.status_code == 200 and r.json()["status"] == "pending" and r.json()["review_note"] is None


def test_sell_needs_price_label_others_drop_it(client, db):
    w = seed_world(client, db)
    bad = client.post(
        f"{API}/listings",
        headers=w["owner"],
        json={"community_id": w["community"], "title": "Guitar", "category": "music", "listing_type": "sell"},
    )
    assert bad.status_code == 422
    ok = create_listing(
        client,
        w["owner"],
        w["community"],
        title="Guitar",
        category="music",
        listing_type="sell",
        price_label="LKR 5,000",
    )
    assert ok["price_label"] == "LKR 5,000"
    free = create_listing(
        client, w["owner"], w["community"], title="Old books", category="books", price_label="LKR 1"
    )
    assert free["price_label"] is None
    assert (
        client.post(
            f"{API}/listings",
            headers=w["owner"],
            json={
                **{"community_id": w["community"], "title": "X item", "listing_type": "donate"},
                "category": "weapons",
            },
        ).status_code
        == 422
    )


def test_material_edit_resubmits_but_quantity_and_price_do_not(client, db):
    w = seed_world(client, db)
    x = create_listing(client, w["owner"], w["community"], quantity=3)
    approve(client, w["admin"], x["id"])
    r = client.patch(
        f"{API}/listings/{x['id']}", headers=w["owner"], json={"quantity": 5, "area_name": "Peradeniya"}
    )
    assert r.status_code == 200 and r.json()["status"] == "approved" and r.json()["quantity_available"] == 5
    r = client.patch(f"{API}/listings/{x['id']}", headers=w["owner"], json={"description": "Now with remote"})
    assert r.json()["status"] == "pending"
    db.expire_all()
    assert db.get(Listing, uuid.UUID(x["id"])).embedding is None  # stale embedding cleared
    assert client.get(f"{API}/listings/{x['id']}").status_code == 404  # hidden again until re-approved
    assert (
        client.patch(f"{API}/listings/{x['id']}", headers=w["other"], json={"title": "Hacked"}).status_code
        == 404
    )


def test_quantity_cannot_drop_below_reserved(client, db):
    w = seed_world(client, db)
    x = create_listing(client, w["owner"], w["community"], quantity=3)
    approve(client, w["admin"], x["id"])
    row = db.get(Listing, uuid.UUID(x["id"]))
    row.quantity_available = 1  # 2 units reserved by accepted exchanges
    db.commit()
    assert (
        client.patch(f"{API}/listings/{x['id']}", headers=w["owner"], json={"quantity": 1}).status_code == 400
    )
    r = client.patch(f"{API}/listings/{x['id']}", headers=w["owner"], json={"quantity": 4})
    assert r.json()["quantity_total"] == 4 and r.json()["quantity_available"] == 2


def test_public_browse_filters_and_pagination(client, db):
    w = seed_world(client, db)
    for title, cat, typ in [
        ("Fan", "appliances", "donate"),
        ("Novel", "books", "swap"),
        ("Cooker", "kitchen", "donate"),
    ]:
        approve(
            client,
            w["admin"],
            create_listing(client, w["owner"], w["community"], title=title, category=cat, listing_type=typ)[
                "id"
            ],
        )
    assert len(client.get(f"{API}/listings").json()) == 3
    assert [x["title"] for x in client.get(f"{API}/listings", params={"category": "books"}).json()] == [
        "Novel"
    ]
    assert len(client.get(f"{API}/listings", params={"type": "donate"}).json()) == 2
    assert len(client.get(f"{API}/listings", params={"limit": 2}).json()) == 2
    assert client.get(f"{API}/listings", params={"condition": "worn"}).json() == []
    assert len(client.get(f"{API}/listings/mine", headers=w["owner"]).json()) == 3


def test_exact_location_only_for_owner_and_admin(client, db):
    w = seed_world(client, db)
    x = create_listing(client, w["owner"], w["community"])
    approve(client, w["admin"], x["id"])
    url = f"{API}/listings/{x['id']}"
    assert client.get(url, headers=w["owner"]).json()["location"]["lat"] == 7.2906
    assert client.get(url, headers=w["admin"]).json()["location"] is not None
    for h in (None, w["other"]):
        assert client.get(url, headers=h or {}).json()["location"] is None


def test_deactivate_by_owner_and_admin_removal(client, db):
    w = seed_world(client, db)
    a = create_listing(client, w["owner"], w["community"], title="Owner removes")
    b = create_listing(client, w["owner"], w["community"], title="Admin removes")
    approve(client, w["admin"], a["id"])
    approve(client, w["admin"], b["id"])
    assert client.delete(f"{API}/listings/{a['id']}", headers=w["other"]).status_code == 404
    assert client.delete(f"{API}/listings/{a['id']}", headers=w["owner"]).status_code == 204
    assert client.delete(f"{API}/listings/{b['id']}", headers=w["admin"]).status_code == 204
    assert client.get(f"{API}/listings").json() == []
    assert client.delete(f"{API}/listings/{a['id']}", headers=w["owner"]).status_code == 409
    assert (
        db.query(Notification).filter_by(type="listing_removed").count() == 1
    )  # only the admin removal notifies


def _complete_three_exchanges(db, listing_id, requester_id):
    for _ in range(3):
        db.add(
            ExchangeRequest(
                listing_id=uuid.UUID(listing_id),
                requester_id=requester_id,
                quantity=1,
                status=ExchangeStatus.completed,
            )
        )
    db.commit()


def test_trusted_member_is_auto_approved(client, db):
    w = seed_world(client, db)
    seed = create_listing(client, w["owner"], w["community"], title="Seed item")
    approve(client, w["admin"], seed["id"])
    assert create_listing(client, w["owner"], w["community"], title="Before trust")["status"] == "pending"
    _complete_three_exchanges(
        db, seed["id"], uuid.UUID(client.get(f"{API}/auth/me", headers=w["other"]).json()["id"])
    )
    fast = create_listing(client, w["owner"], w["community"], title="Fast lane")
    assert fast["status"] == "approved"
    assert db.query(AuditLog).filter_by(action="auto_approved").count() == 1
    db.expire_all()
    assert (
        db.get(Listing, uuid.UUID(fast["id"])).embedding is not None
    )  # auto-approved items still get embedded


def test_one_rejection_ends_auto_approval(client, db):
    w = seed_world(client, db)
    good = create_listing(client, w["owner"], w["community"], title="Good item")
    approve(client, w["admin"], good["id"])
    bad = create_listing(client, w["owner"], w["community"], title="Dodgy item")
    approve(client, w["admin"], bad["id"], status="rejected", note="No")
    _complete_three_exchanges(
        db, good["id"], uuid.UUID(client.get(f"{API}/auth/me", headers=w["other"]).json()["id"])
    )
    assert create_listing(client, w["owner"], w["community"], title="After rejection")["status"] == "pending"


# ---------------- images ----------------
def _upload(client, headers, listing_id, data=None, mime="image/jpeg"):
    return client.post(
        f"{API}/listings/{listing_id}/images",
        headers=headers,
        files={"file": ("a.jpg", data or jpeg_bytes(), mime)},
    )


def test_image_upload_strips_exif_and_gps(client, db, storage):
    w = seed_world(client, db)
    x = create_listing(client, w["owner"], w["community"])
    r = _upload(client, w["owner"], x["id"], jpeg_bytes(exif=True))
    assert r.status_code == 201 and r.json()["url"].startswith("http://test/media/")
    saved = next(storage.dir.iterdir()).read_bytes()
    exif = Image.open(io.BytesIO(saved)).getexif()
    assert dict(exif) == {} and not exif.get_ifd(0x8825)  # nothing left, GPS included
    # and the original upload really did carry it (so the test proves something)
    assert Image.open(io.BytesIO(jpeg_bytes(exif=True))).getexif().get(0x010F) == "SecretCamMaker"


def test_image_rules_type_size_owner_limit_and_order(client, db, storage):
    w = seed_world(client, db)
    x = create_listing(client, w["owner"], w["community"])
    assert _upload(client, w["other"], x["id"]).status_code == 404  # not yours
    assert _upload(client, w["owner"], x["id"], b"%PDF-1.4", "application/pdf").status_code == 415
    assert _upload(client, w["owner"], x["id"], b"definitely not a jpeg", "image/jpeg").status_code == 415
    assert _upload(client, w["owner"], x["id"], jpeg_bytes() + b"0" * (5 * 1024 * 1024)).status_code == 413
    fake_header_only = b"\xff\xd8\xff" + b"garbage" * 10  # passes the signature check but is not decodable
    assert _upload(client, w["owner"], x["id"], fake_header_only).status_code == 415
    ids = [_upload(client, w["owner"], x["id"]).json() for _ in range(5)]
    assert [i["position"] for i in ids] == [0, 1, 2, 3, 4]
    assert _upload(client, w["owner"], x["id"]).status_code == 409  # max 5
    detail = client.get(f"{API}/listings/{x['id']}", headers=w["owner"]).json()
    assert len(detail["images"]) == 5 and detail["image_url"] == detail["images"][0]["url"]
    assert (
        client.delete(f"{API}/listings/{x['id']}/images/{ids[0]['id']}", headers=w["owner"]).status_code
        == 204
    )


def test_adding_image_to_approved_listing_resubmits(client, db, storage):
    w = seed_world(client, db)
    x = create_listing(client, w["owner"], w["community"])
    approve(client, w["admin"], x["id"])
    _upload(client, w["owner"], x["id"])
    assert client.get(f"{API}/listings/{x['id']}", headers=w["owner"]).json()["status"] == "pending"


def test_cloudinary_request_is_signed_correctly():
    seen = {}

    def handler(request: httpx.Request):
        seen["body"] = request.content.decode(errors="ignore")
        return httpx.Response(200, json={"secure_url": "https://res.cloudinary.com/demo/x.jpg"})

    s = CloudinaryStorage("demo", "KEY", "SECRET", transport=httpx.MockTransport(handler))
    assert s.save(b"jpegbytes") == "https://res.cloudinary.com/demo/x.jpg"
    import hashlib
    import re

    ts = re.search(r'name="timestamp"\r\n\r\n(\d+)', seen["body"]).group(1)
    sig = re.search(r'name="signature"\r\n\r\n([0-9a-f]+)', seen["body"]).group(1)
    assert sig == hashlib.sha1(f"folder=resource&timestamp={ts}SECRET".encode()).hexdigest()
    assert "SECRET" not in seen["body"]  # the secret never leaves the server
