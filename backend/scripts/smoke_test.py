"""Gate 1 check: walk the whole vertical slice against a running API (local or the deployed site).

  python -m scripts.smoke_test http://localhost:8000
  python -m scripts.smoke_test https://your-api.onrender.com

Creates throw-away accounts and one community with random names; touches nothing else. Exit code 1 on failure.
register -> create community -> join -> approve member -> list -> pending is hidden -> approve -> public browse
-> search -> request from outside the community -> accept -> contact revealed -> both complete -> feedback -> impact
"""

import io
import sys
import uuid

import httpx

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/") + "/api/v1"
RUN = uuid.uuid4().hex[:8]
failures = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global failures
    print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"   <- {detail}" if not ok and detail else ""))
    failures += 0 if ok else 1


def tiny_jpeg() -> bytes | None:
    try:
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (32, 24), (30, 120, 200)).save(buf, "JPEG")
        return buf.getvalue()
    except ImportError:
        return None


def main() -> None:
    http = httpx.Client(timeout=60)  # generous: Render's free tier can take a while to wake up

    def call(method, path, headers=None, **kw):
        return http.request(method, BASE + path, headers=headers, **kw)

    def signup(name):
        r = call(
            "POST",
            "/auth/register",
            json={
                "email": f"{name.lower()}-{RUN}@example.com",
                "password": "smoke-pass-123",
                "full_name": name,
            },
        )
        if r.status_code != 201:
            raise SystemExit(f"Could not register {name}: HTTP {r.status_code} {r.text[:200]}")
        return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.status_code

    print(f"Smoke test against {BASE} (run {RUN})")
    r = http.get(BASE.replace("/api/v1", "") + "/health")
    check("API is up (/health)", r.status_code == 200, r.text)

    admin, c1 = signup("Admin")
    owner, c2 = signup("Owner")
    asker, c3 = signup("Asker")
    check("three accounts registered", c1 == c2 == c3 == 201, f"{c1},{c2},{c3}")
    check(
        "log in works",
        call(
            "POST", "/auth/login", json={"email": f"owner-{RUN}@example.com", "password": "smoke-pass-123"}
        ).status_code
        == 200,
    )
    call("PATCH", "/users/me", owner, json={"phone": "0771234567"})

    r = call(
        "POST",
        "/communities",
        admin,
        json={"name": f"Smoke Community {RUN}", "type": "area", "lat": 7.29, "lng": 80.63},
    )
    check(
        "community created (creator is admin)",
        r.status_code == 201 and r.json()["my_role"] == "admin",
        r.text,
    )
    cid = r.json().get("id", "")

    check("owner requests to join", call("POST", f"/communities/{cid}/join", owner).status_code == 201)
    pending = call("GET", f"/communities/{cid}/members", admin).json()
    check("admin sees the join request", len(pending) == 1)
    owner_id = call("GET", "/auth/me", owner).json()["id"]
    check(
        "admin approves the member",
        call(
            "PATCH", f"/communities/{cid}/members/{owner_id}", admin, json={"status": "approved"}
        ).status_code
        == 200,
    )

    r = call(
        "POST",
        "/listings",
        owner,
        json={
            "community_id": cid,
            "title": f"Table fan {RUN}",
            "description": "Small desk fan",
            "category": "appliances",
            "condition": "good",
            "quantity": 1,
            "listing_type": "donate",
            "lat": 7.2906,
            "lng": 80.6337,
            "area_name": "Kandy",
        },
    )
    check("owner lists an item (pending)", r.status_code == 201 and r.json()["status"] == "pending", r.text)
    lid = r.json().get("id", "")
    img = tiny_jpeg()
    if img:
        r = call("POST", f"/listings/{lid}/images", owner, files={"file": ("fan.jpg", img, "image/jpeg")})
        check("image uploaded", r.status_code == 201, r.text)
    check("pending listing is hidden from the public", call("GET", f"/listings/{lid}").status_code == 404)
    check(
        "admin sees it in the approval queue",
        lid in [x["id"] for x in call("GET", f"/communities/{cid}/listings", admin).json()],
    )
    check(
        "admin approves the listing",
        call("PATCH", f"/listings/{lid}/approval", admin, json={"status": "approved"}).status_code == 200,
    )

    r = call("GET", f"/listings/{lid}")
    check(
        "approved listing is public, with badge and no exact location",
        r.status_code == 200
        and r.json()["community"]["name"].startswith("Smoke")
        and r.json()["location"] is None,
        r.text,
    )
    check(
        "public browse lists it",
        lid in [x["id"] for x in call("GET", "/listings", params={"community_id": cid}).json()],
    )
    r = call("GET", "/search", params={"q": "table fan", "lat": 7.29, "lng": 80.63, "radius": 20})
    hit = [x for x in r.json().get("results", []) if x["listing_id"] == lid]
    check(
        f"search finds it with a reason (mode={r.json().get('mode')})",
        r.status_code == 200 and bool(hit) and bool(hit[0]["reason"]),
        r.text[:200],
    )

    r = call(
        "POST",
        "/exchanges",
        asker,
        json={"listing_id": lid, "quantity": 1, "message": "Can I collect Friday?"},
    )
    check(
        "someone outside the community requests it",
        r.status_code == 201 and r.json()["contact"] is None,
        r.text,
    )
    eid = r.json().get("id", "")
    r = call("POST", f"/exchanges/{eid}/accept", owner)
    check(
        "owner accepts; contact details revealed",
        r.status_code == 200 and r.json()["contact"] is not None,
        r.text,
    )
    check(
        "requester sees the owner's phone",
        call("GET", f"/exchanges/{eid}", asker).json()["contact"]["phone"] == "0771234567",
    )
    check(
        "stock reserved (listing leaves public browse)",
        lid not in [x["id"] for x in call("GET", "/listings", params={"community_id": cid}).json()],
    )
    call("POST", f"/exchanges/{eid}/complete", asker)
    r = call("POST", f"/exchanges/{eid}/complete", owner)
    check(
        "both confirm: exchange completed", r.status_code == 200 and r.json()["status"] == "completed", r.text
    )
    r = call("POST", f"/exchanges/{eid}/feedback", asker, json={"usefulness": 5, "would_have_bought": True})
    check("recipient leaves feedback", r.status_code == 201, r.text)
    s = call("GET", "/impact/summary", params={"community_id": cid}).json()
    check(
        "impact dashboard counts it",
        s.get("items_reused") == 1 and s.get("purchases_avoided") == 1,
        str(s)[:200],
    )

    print(f"\n{'ALL CHECKS PASSED: Gate 1 slice works' if not failures else f'{failures} CHECK(S) FAILED'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
