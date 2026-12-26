import logging

from app.ai.client import AIUnavailable, GeminiClient

log = logging.getLogger(__name__)


def listing_text(title: str, description: str, category: str) -> str:
    """Spec 10.3: embed title + description + category."""
    return f"{title}. {description} Category: {category}".strip()


def embed_document(client: GeminiClient, text: str) -> list[float] | None:
    try:
        return client.embed(text, "RETRIEVAL_DOCUMENT")
    except AIUnavailable as e:
        log.warning("document embedding failed: %s", e)
        return None


def embed_query(client: GeminiClient, query: str) -> list[float] | None:
    """None means 'fall back to keyword search'."""
    if not query.strip():
        return None
    try:
        return client.embed(query, "RETRIEVAL_QUERY")
    except AIUnavailable as e:
        log.warning("query embedding failed, using keyword fallback: %s", e)
        return None
