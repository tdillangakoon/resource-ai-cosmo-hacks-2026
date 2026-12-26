"""Test doubles for Gemini. FakeClient embeds by hashing words, so word overlap ~ similarity."""

import hashlib
import math

from app.ai.client import AIUnavailable

DIM = 768


def fake_vector(text: str) -> list[float]:
    v = [0.0] * DIM
    for w in text.lower().replace(".", " ").replace(",", " ").split():
        h = int(hashlib.md5(w.encode()).hexdigest(), 16)
        v[h % DIM] += 1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class FakeClient:
    enabled = True

    def __init__(self, json_response: dict | None = None, fail: bool = False):
        self.json_response = json_response
        self.fail = fail

    def embed(self, text, task_type="RETRIEVAL_DOCUMENT"):
        if self.fail:
            raise AIUnavailable("down")
        return fake_vector(text)

    def generate_json(self, prompt, image=None, mime="image/jpeg"):
        if self.fail or self.json_response is None:
            raise AIUnavailable("down")
        return self.json_response
