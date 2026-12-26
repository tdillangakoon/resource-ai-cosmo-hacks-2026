from app.db.models import Notification
from tests.helpers import (
    API,
    add_open_community,
    join_and_approve,
    make_platform_admin,
    new_community,
    signup,
    user_id,
)


def test_creator_becomes_admin_and_sees_join_code(client):
    admin = signup(client, "Amal Admin")
    c = new_community(client, admin)
    assert c["my_role"] == "admin" and c["my_status"] == "approved" and c["verified"] is False
    assert c["join_code"] and len(c["join_code"]) == 6
    # anonymous visitors and ordinary members never see the code
    assert client.get(f"{API}/communities/{c['id']}").json()["join_code"] is None
    other = signup(client, "Ravi Requester")
    assert client.get(f"{API}/communities/{c['id']}", headers=other).json()["join_code"] is None


def test_duplicate_name_and_open_type_rules(client, db):
    admin = signup(client, "Amal Admin")
    new_community(client, admin, name="Kandy Uni", type_="university")
    dup = client.post(f"{API}/communities", headers=admin, json={"name": "Kandy Uni", "type": "area"})
    assert dup.status_code == 409
    assert (
        client.post(f"{API}/communities", headers=admin, json={"name": "Anyone", "type": "open"}).status_code
        == 403
    )


def test_list_and_filter_communities_publicly(client):
    admin = signup(client, "Amal Admin")
    new_community(client, admin, name="Kandy Uni", type_="university")
    new_community(client, admin, name="Peradeniya Area", type_="area")
    assert len(client.get(f"{API}/communities").json()) == 2
    assert [c["name"] for c in client.get(f"{API}/communities", params={"type": "area"}).json()] == [
        "Peradeniya Area"
    ]
    assert len(client.get(f"{API}/communities", params={"q": "kandy"}).json()) == 1


def test_join_request_approval_flow_and_notifications(client, db):
    admin = signup(client, "Amal Admin")
    c = new_community(client, admin)
    member = signup(client, "Ravi Requester")

    r = client.post(f"{API}/communities/{c['id']}/join", headers=member)
    assert r.status_code == 201 and r.json()["status"] == "pending"
    assert client.post(f"{API}/communities/{c['id']}/join", headers=member).status_code == 409

    pending = client.get(f"{API}/communities/{c['id']}/members", headers=admin).json()
    assert [m["full_name"] for m in pending] == ["Ravi Requester"]
    assert db.query(Notification).filter_by(type="join_request").count() == 1  # admin was told

    uid = user_id(client, member)
    ok = client.patch(
        f"{API}/communities/{c['id']}/members/{uid}", headers=admin, json={"status": "approved"}
    )
    assert ok.status_code == 200 and ok.json()["status"] == "approved"
    assert db.query(Notification).filter_by(type="membership_approved").count() == 1
    mine = client.get(f"{API}/communities/mine", headers=member).json()
    assert mine[0]["status"] == "approved"


def test_only_that_communitys_admin_can_manage_members(client):
    admin = signup(client, "Amal Admin")
    c = new_community(client, admin)
    stranger_admin = signup(client, "Sunil Other")
    new_community(client, stranger_admin, name="Another Place", type_="area")
    member = signup(client, "Ravi Requester")
    client.post(f"{API}/communities/{c['id']}/join", headers=member)
    uid = user_id(client, member)
    for h in (member, stranger_admin):
        assert client.get(f"{API}/communities/{c['id']}/members", headers=h).status_code == 403
        assert (
            client.patch(
                f"{API}/communities/{c['id']}/members/{uid}", headers=h, json={"status": "approved"}
            ).status_code
            == 403
        )
    assert client.get(f"{API}/communities/{c['id']}/members").status_code == 401


def test_rejected_member_cannot_just_rejoin(client):
    admin = signup(client, "Amal Admin")
    c = new_community(client, admin)
    member = signup(client, "Ravi Requester")
    client.post(f"{API}/communities/{c['id']}/join", headers=member)
    client.patch(
        f"{API}/communities/{c['id']}/members/{user_id(client, member)}",
        headers=admin,
        json={"status": "rejected"},
    )
    assert client.post(f"{API}/communities/{c['id']}/join", headers=member).status_code == 409


def test_university_join_code_auto_approves_and_wrong_code_fails(client):
    admin = signup(client, "Amal Admin")
    c = new_community(client, admin)
    student = signup(client, "Ravi Requester")
    bad = client.post(f"{API}/communities/{c['id']}/join", headers=student, json={"join_code": "WRONG1"})
    assert bad.status_code == 400
    good = client.post(
        f"{API}/communities/{c['id']}/join", headers=student, json={"join_code": c["join_code"].lower()}
    )
    assert good.status_code == 201 and good.json()["status"] == "approved"


def test_register_auto_joins_open_community_and_open_joins_instantly(client, db):
    open_c = add_open_community(db)
    h = signup(client, "Nimal Newbie")
    mine = client.get(f"{API}/communities/mine", headers=h).json()
    assert mine[0]["community_name"] == "Open Community" and mine[0]["status"] == "approved"
    other_open_join = client.post(f"{API}/communities/{open_c.id}/join", headers=h)
    assert other_open_join.status_code == 409  # already in


def test_platform_admin_can_verify_but_members_cannot(client, db):
    admin = signup(client, "Amal Admin")
    c = new_community(client, admin)
    assert (
        client.patch(
            f"{API}/communities/{c['id']}/verify", headers=admin, json={"verified": True}
        ).status_code
        == 403
    )
    boss = signup(client, "Platform Boss")
    make_platform_admin(db, "platform@example.com")
    r = client.patch(f"{API}/communities/{c['id']}/verify", headers=boss, json={"verified": True})
    assert r.status_code == 200 and r.json()["verified"] is True


def test_cannot_demote_a_community_admin_unless_platform_admin(client):
    admin = signup(client, "Amal Admin")
    c = new_community(client, admin)
    co = signup(client, "Co Admin")
    join_and_approve(client, admin, co, c["id"])
    client.patch(
        f"{API}/communities/{c['id']}/members/{user_id(client, co)}",
        headers=admin,
        json={"status": "approved", "role": "admin"},
    )
    r = client.patch(
        f"{API}/communities/{c['id']}/members/{user_id(client, admin)}",
        headers=co,
        json={"status": "rejected"},
    )
    assert r.status_code == 403


def test_profile_update_and_validation(client):
    h = signup(client, "Nimal Newbie")
    r = client.patch(f"{API}/users/me", headers=h, json={"phone": "0771234567", "preferred_language": "si"})
    assert r.status_code == 200 and r.json()["phone"] == "0771234567"
    assert client.patch(f"{API}/users/me", headers=h, json={"preferred_language": "fr"}).status_code == 422
