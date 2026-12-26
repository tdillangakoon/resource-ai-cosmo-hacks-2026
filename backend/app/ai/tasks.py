"""Background work. Call embed_listing(...) via BackgroundTasks after a listing is approved."""

import logging
import uuid

from sqlalchemy.orm import Session

from app.ai.client import GeminiClient, get_ai_client
from app.ai.embeddings import embed_document, listing_text
from app.db.models import Listing, WantedPost
from app.db.session import SessionLocal

log = logging.getLogger(__name__)


def embed_listing_in_session(db: Session, listing_id: uuid.UUID, client: GeminiClient) -> bool:
    listing = db.get(Listing, listing_id)
    if listing is None:
        return False
    vec = embed_document(client, listing_text(listing.title, listing.description, listing.category))
    if vec is None:
        return False  # stays NULL; the backfill script retries later
    listing.embedding = vec
    db.commit()
    return True


def embed_listing(listing_id: uuid.UUID) -> None:
    """Entry point for FastAPI BackgroundTasks (opens its own DB session)."""
    with SessionLocal() as db:
        ok = embed_listing_in_session(db, listing_id, get_ai_client())
        if not ok:
            log.warning("listing %s not embedded; run scripts/backfill_embeddings.py", listing_id)


def embed_wanted_in_session(db: Session, post_id: uuid.UUID, client: GeminiClient) -> bool:
    post = db.get(WantedPost, post_id)
    if post is None:
        return False
    vec = embed_document(client, post.text)
    if vec is None:
        return False
    post.embedding = vec
    db.commit()
    return True
