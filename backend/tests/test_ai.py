import json

import httpx
import pytest

from app.ai.client import AIUnavailable, GeminiClient, get_ai_client
from app.ai.photo_listing import listing_from_photo
from app.main import app
from tests.fakes import DIM, FakeClient

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100


def make_client(handler):
    return GeminiClient("key", "embed-model", "vision-model", DIM, transport=httpx.MockTransport(handler))


def test_embed_normalises_and_sends_expected_request():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["key"] = request.headers["x-goog-api-key"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"embedding": {"values": [3.0, 4.0] + [0.0] * (DIM - 2)}})

    vec = make_client(handler).embed("fan", "RETRIEVAL_QUERY")
    assert vec[0] == pytest.approx(0.6) and vec[1] == pytest.approx(0.8)
    assert seen["url"].endswith("/models/embed-model:embedContent")
    assert seen["key"] == "key"
    assert seen["body"]["outputDimensionality"] == DIM
    assert seen["body"]["taskType"] == "RETRIEVAL_QUERY"


@pytest.mark.parametrize("response", [httpx.Response(429), httpx.Response(500), httpx.Response(200, json={})])
def test_client_failures_become_ai_unavailable(response):
    with pytest.raises(AIUnavailable):
        make_client(lambda r: response).embed("fan")


def test_missing_key_is_ai_unavailable():
    with pytest.raises(AIUnavailable):
        GeminiClient("", "m", "v", DIM).embed("fan")


def test_generate_json_strips_code_fences():
    body = {"candidates": [{"content": {"parts": [{"text": '```json\n{"title": "Fan"}\n```'}]}}]}
    assert make_client(lambda r: httpx.Response(200, json=body)).generate_json("p") == {"title": "Fan"}


def test_photo_listing_sanitises_model_output():
    fake = FakeClient(
        {"title": " Table fan ", "category": "Gadgets", "condition": "excellent", "suggested_type": "rent"}
    )
    res = listing_from_photo(fake, JPEG, "image/jpeg")
    assert res.ai_used and res.draft
    assert res.draft.title == "Table fan"
    assert res.draft.category == "other"  # unknown values fall back, never reach the DB
    assert res.draft.condition == "good"
    assert res.draft.suggested_type == "donate"


def test_photo_listing_falls_back_to_manual_form():
    res = listing_from_photo(FakeClient(fail=True), JPEG, "image/jpeg")
    assert not res.ai_used and res.draft is None and "manually" in res.message


def test_photo_listing_flags_prohibited_items():
    res = listing_from_photo(
        FakeClient({"title": "Paracetamol", "prohibited": True, "prohibited_reason": "medicine"}),
        JPEG,
        "image/jpeg",
    )
    assert res.draft.prohibited and res.draft.prohibited_reason == "medicine"


# ---- endpoint ----
def auth_header(client):
    r = client.post(
        "/api/v1/auth/register", json={"email": "a@b.com", "password": "password123", "full_name": "A"}
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def with_fake(client):
    fake = FakeClient({"title": "Table fan", "category": "appliances", "condition": "good"})
    app.dependency_overrides[get_ai_client] = lambda: fake
    yield client


def test_endpoint_requires_login(with_fake):
    r = with_fake.post("/api/v1/ai/listing-from-photo", files={"file": ("a.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 401


def test_endpoint_happy_path(with_fake):
    r = with_fake.post(
        "/api/v1/ai/listing-from-photo",
        headers=auth_header(with_fake),
        files={"file": ("a.jpg", JPEG, "image/jpeg")},
        data={"note": "works fine"},
    )
    assert r.status_code == 200
    assert r.json()["draft"]["title"] == "Table fan"


def test_endpoint_rejects_wrong_type_fake_extension_and_big_files(with_fake):
    h = auth_header(with_fake)
    url = "/api/v1/ai/listing-from-photo"
    assert (
        with_fake.post(url, headers=h, files={"file": ("a.pdf", b"%PDF", "application/pdf")}).status_code
        == 415
    )
    # claims to be a JPEG but the bytes say otherwise
    assert (
        with_fake.post(url, headers=h, files={"file": ("a.jpg", b"notanimage", "image/jpeg")}).status_code
        == 415
    )
    big = JPEG + b"0" * (5 * 1024 * 1024)
    assert with_fake.post(url, headers=h, files={"file": ("a.jpg", big, "image/jpeg")}).status_code == 413


def test_translate_endpoint_and_fallback(client):
    h = auth_header(client)
    url = "/api/v1/ai/translate"
    app.dependency_overrides[get_ai_client] = lambda: FakeClient({"translation": "මේසයේ විදුලි පංකාවක්"})
    r = client.post(url, headers=h, json={"text": "A table fan", "target": "si"})
    assert r.status_code == 200 and r.json() == {
        "translated": True,
        "text": "මේසයේ විදුලි පංකාවක්",
        "target": "si",
    }
    app.dependency_overrides[get_ai_client] = lambda: FakeClient(fail=True)
    down = client.post(url, headers=h, json={"text": "A table fan", "target": "ta"}).json()
    assert down == {"translated": False, "text": "A table fan", "target": "ta"}  # original text, flagged
    assert client.post(url, headers=h, json={"text": "x", "target": "fr"}).status_code == 422
    assert client.post(url, json={"text": "x", "target": "si"}).status_code == 401
