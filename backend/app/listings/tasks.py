import logging
import uuid

from sqlalchemy.orm import sessionmaker

from app.ai.client import GeminiClient
from app.ai.tasks import embed_listing_in_session
from app.db.models import Listing, ListingStatus
from app.wanted.service import match_wanted

log = logging.getLogger(__name__)


def post_approval(session_factory: sessionmaker, listing_id: uuid.UUID, client: GeminiClient) -> None:
    """Runs in a FastAPI background task after approval: embed (spec design decision 3), then match wanted posts.
    Any failure leaves the listing approved and searchable by keyword; the backfill script retries embedding."""
    with session_factory() as db:
        listing = db.get(Listing, listing_id)
        if listing is None or listing.status != ListingStatus.approved:
            return
        if listing.embedding is None:
            embed_listing_in_session(db, listing_id, client)
            db.refresh(listing)
        try:
            n = match_wanted(db, listing)
            if n:
                log.info("listing %s matched %d wanted posts", listing_id, n)
        except Exception:  # never let matching break approval
            log.exception("wanted matching failed for %s", listing_id)
