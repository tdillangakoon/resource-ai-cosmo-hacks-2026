import io

from PIL import Image

from app.db.models import Community, CommunityType, Listing, User, UserRole

API = "/api/v1"


def signup(client, name="Kasun Perera", email=None):
    email = email or f"{name.split()[0].lower()}@example.com"
    r = client.post(
        f"{API}/auth/register", json={"email": email, "password": "password123", "full_name": name}
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def user_id(client, headers):
    return client.get(f"{API}/auth/me", headers=headers).json()["id"]


def make_platform_admin(db, email):
    u = db.query(User).filter_by(email=email).one()
    u.role = UserRole.platform_admin
    db.commit()


def new_community(client, headers, name="Kandy University", type_="university", **extra):
    r = client.post(f"{API}/communities", headers=headers, json={"name": name, "type": type_, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def join_and_approve(client, admin_headers, member_headers, community_id):
    assert client.post(f"{API}/communities/{community_id}/join", headers=member_headers).status_code == 201
    uid = user_id(client, member_headers)
    r = client.patch(
        f"{API}/communities/{community_id}/members/{uid}", headers=admin_headers, json={"status": "approved"}
    )
    assert r.status_code == 200, r.text


LISTING = {
    "title": "Table fan, works well",
    "description": "Small 3-speed desk fan",
    "category": "appliances",
    "condition": "good",
    "quantity": 1,
    "listing_type": "donate",
    "lat": 7.2906,
    "lng": 80.6337,
    "area_name": "Kandy",
}


def create_listing(client, headers, community_id, **over):
    r = client.post(
        f"{API}/listings", headers=headers, json={**LISTING, "community_id": community_id, **over}
    )
    assert r.status_code == 201, r.text
    return r.json()


def approve(client, admin_headers, listing_id, status="approved", note=None):
    r = client.patch(
        f"{API}/listings/{listing_id}/approval", headers=admin_headers, json={"status": status, "note": note}
    )
    assert r.status_code == 200, r.text
    return r.json()


def jpeg_bytes(size=(40, 30), exif=False):
    im = Image.new("RGB", size, (200, 30, 30))
    buf = io.BytesIO()
    if exif:
        ex = Image.Exif()
        ex[0x010F] = "SecretCamMaker"
        ex[0x013B] = "Someone Private"
        ex.get_ifd(0x8825)[1] = "N"  # a GPS IFD entry
        im.save(buf, "JPEG", exif=ex)
    else:
        im.save(buf, "JPEG")
    return buf.getvalue()


def seed_world(client, db):
    """Admin runs 'Kandy University'; owner and requester are approved members. Returns a dict of handles."""
    admin = signup(client, "Amal Admin")
    comm = new_community(client, admin)
    owner = signup(client, "Olivia Owner")
    other = signup(client, "Ravi Requester")
    join_and_approve(client, admin, owner, comm["id"])
    join_and_approve(client, admin, other, comm["id"])
    return {"admin": admin, "owner": owner, "other": other, "community": comm["id"]}


def get_listing_row(db, listing_id):
    db.expire_all()
    return db.get(
        Listing, listing_id if not isinstance(listing_id, str) else __import__("uuid").UUID(listing_id)
    )


def add_open_community(db):
    c = Community(name="Open Community", type=CommunityType.open, verified=True)
    db.add(c)
    db.commit()
    return c
