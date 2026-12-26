P = "/api/v1/auth"
USER = {"email": "Kasun@example.com", "password": "supersecret1", "full_name": "Kasun P"}


def register(client, **over):
    return client.post(f"{P}/register", json={**USER, **over})


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_register_login_me(client):
    r = register(client)
    assert r.status_code == 201
    assert (
        client.post(
            f"{P}/login", json={"email": "kasun@example.com", "password": USER["password"]}
        ).status_code
        == 200
    )
    token = r.json()["access_token"]
    me = client.get(f"{P}/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "kasun@example.com"
    assert me.json()["role"] == "user"
    assert "password" not in me.text


def test_duplicate_email_rejected(client):
    register(client)
    assert register(client, email="kasun@example.com").status_code == 409


def test_wrong_password_and_unknown_user_look_identical(client):
    register(client)
    a = client.post(f"{P}/login", json={"email": USER["email"], "password": "wrongpassword"})
    b = client.post(f"{P}/login", json={"email": "nobody@example.com", "password": "wrongpassword"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_short_password_rejected(client):
    assert register(client, password="short").status_code == 422


def test_me_requires_token(client):
    assert client.get(f"{P}/me").status_code == 401
    assert client.get(f"{P}/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_refresh_and_token_type_separation(client):
    t = register(client).json()
    new = client.post(f"{P}/refresh", json={"refresh_token": t["refresh_token"]})
    assert new.status_code == 200
    # an access token must not work as a refresh token, nor vice versa
    assert client.post(f"{P}/refresh", json={"refresh_token": t["access_token"]}).status_code == 401
    bad = client.get(f"{P}/me", headers={"Authorization": f"Bearer {t['refresh_token']}"})
    assert bad.status_code == 401
