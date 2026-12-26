"""Thin Gemini REST client. Every failure becomes AIUnavailable so callers can fall back."""

import base64
import json
import math
import re
from functools import lru_cache

import httpx

from app.core.config import get_settings

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class AIUnavailable(Exception):
    """Raised for any AI failure: no key, timeout, quota, bad response. Callers must fall back."""


class GeminiClient:
    def __init__(
        self,
        api_key: str,
        embed_model: str,
        vision_model: str,
        dim: int,
        timeout: float = 20.0,
        transport: httpx.BaseTransport | None = None,
    ):
        self.api_key = api_key
        self.embed_model = embed_model
        self.vision_model = vision_model
        self.dim = dim
        self._http = httpx.Client(timeout=timeout, transport=transport)

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def _post(self, model: str, method: str, body: dict) -> dict:
        if not self.enabled:
            raise AIUnavailable("GEMINI_API_KEY is not set")
        try:
            r = self._http.post(
                f"{BASE_URL}/models/{model}:{method}",
                headers={"x-goog-api-key": self.api_key, "content-type": "application/json"},
                json=body,
            )
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise AIUnavailable(f"Gemini request failed: {type(e).__name__}") from e

    def embed(self, text: str, task_type: str = "RETRIEVAL_DOCUMENT") -> list[float]:
        """task_type: RETRIEVAL_DOCUMENT for listings, RETRIEVAL_QUERY for searches."""
        data = self._post(
            self.embed_model,
            "embedContent",
            {
                "content": {"parts": [{"text": text}]},
                "taskType": task_type,
                "outputDimensionality": self.dim,
            },
        )
        try:
            values = [float(v) for v in data["embedding"]["values"]]
        except (KeyError, TypeError, ValueError) as e:
            raise AIUnavailable("Unexpected embedding response") from e
        if len(values) != self.dim:
            raise AIUnavailable(f"Expected {self.dim} dims, got {len(values)}")
        # Reduced-dimension vectors are not unit length; normalise so cosine scores are comparable
        norm = math.sqrt(sum(v * v for v in values)) or 1.0
        return [v / norm for v in values]

    def generate_json(self, prompt: str, image: bytes | None = None, mime: str = "image/jpeg") -> dict:
        parts: list[dict] = [{"text": prompt}]
        if image is not None:
            parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(image).decode()}})
        data = self._post(
            self.vision_model,
            "generateContent",
            {
                "contents": [{"parts": parts}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
            },
        )
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
            parsed = json.loads(text)
        except (KeyError, IndexError, TypeError, ValueError) as e:
            raise AIUnavailable("Unexpected generation response") from e
        if not isinstance(parsed, dict):
            raise AIUnavailable("Model did not return a JSON object")
        return parsed


@lru_cache
def _client() -> GeminiClient:
    s = get_settings()
    return GeminiClient(
        s.gemini_api_key,
        s.gemini_embed_model,
        s.gemini_vision_model,
        s.embedding_dim,
        s.gemini_timeout_seconds,
    )


def get_ai_client() -> GeminiClient:
    """FastAPI dependency; tests override it with a fake."""
    return _client()
