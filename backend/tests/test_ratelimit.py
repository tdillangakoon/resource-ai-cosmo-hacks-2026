from app.ai.client import get_ai_client
from app.core import ratelimit
from app.core.config import get_settings
from app.core.ratelimit import RateLimiter
from app.main import app
from tests.fakes import FakeClient
from tests.helpers import API, signup


def test_window_slides(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    rl = RateLimiter()
    assert [rl.check("k", 3, 60) for _ in range(3)] == [0, 0, 0]
    wait = rl.check("k", 3, 60)
    assert 1 <= wait <= 61  # blocked, told when to retry
    assert rl.check("other-key", 3, 60) == 0  # keys are independent
    now[0] += 61
    assert rl.check("k", 3, 60) == 0  # window passed


def test_login_is_limited_per_ip_with_retry_after(client):
    body = {"email": "nobody@example.com", "password": "whatever123"}
    codes = [client.post(f"{API}/auth/login", json=body).status_code for _ in range(31)]
    assert codes[:30] == [401] * 30 and codes[30] == 429
    r = client.post(f"{API}/auth/login", json=body)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1


def test_ai_endpoints_are_limited_per_user_not_per_ip(client):
    app.dependency_overrides[get_ai_client] = lambda: FakeClient({"translation": "x"})
    a, b = signup(client, "Alice A"), signup(client, "Bob B")
    for _ in range(15):
        assert (
            client.post(f"{API}/ai/translate", headers=a, json={"text": "hi", "target": "si"}).status_code
            == 200
        )
    assert (
        client.post(f"{API}/ai/translate", headers=a, json={"text": "hi", "target": "si"}).status_code == 429
    )
    assert (
        client.post(f"{API}/ai/translate", headers=b, json={"text": "hi", "target": "si"}).status_code == 200
    )


def test_limiter_can_be_switched_off(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", False)
    body = {"email": "nobody@example.com", "password": "whatever123"}
    assert all(client.post(f"{API}/auth/login", json=body).status_code == 401 for _ in range(35))


def test_retry_after_is_readable_by_a_cross_origin_frontend(client):
    """The Vercel frontend calls the Render API cross-origin; without this header exposed the countdown is lost."""
    origin = get_settings().frontend_origin.split(",")[0]
    body = {"email": "nobody@example.com", "password": "whatever123"}
    for _ in range(30):
        client.post(f"{API}/auth/login", json=body, headers={"Origin": origin})
    r = client.post(f"{API}/auth/login", json=body, headers={"Origin": origin})
    assert r.status_code == 429
    assert "retry-after" in r.headers["access-control-expose-headers"].lower()
    assert r.headers["access-control-allow-origin"] == origin
    # and an unknown origin gets no CORS permission at all
    other = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers
