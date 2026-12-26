"""Embed every approved listing / open wanted post that has no embedding yet (safe to re-run).

python -m scripts.backfill_embeddings
"""

from sqlalchemy import select

from app.ai.client import get_ai_client
from app.ai.tasks import embed_listing_in_session, embed_wanted_in_session
from app.db.models import Listing, ListingStatus, WantedPost
from app.db.session import SessionLocal


def main() -> None:
    client = get_ai_client()
    if not client.enabled:
        raise SystemExit("GEMINI_API_KEY is not set")
    with SessionLocal() as db:
        listing_ids = db.scalars(
            select(Listing.id).where(Listing.status == ListingStatus.approved, Listing.embedding.is_(None))
        ).all()
        wanted_ids = db.scalars(
            select(WantedPost.id).where(WantedPost.status == "open", WantedPost.embedding.is_(None))
        ).all()
        ok = sum(embed_listing_in_session(db, i, client) for i in listing_ids)
        ok_w = sum(embed_wanted_in_session(db, i, client) for i in wanted_ids)
    print(f"Listings: {ok}/{len(listing_ids)} embedded. Wanted posts: {ok_w}/{len(wanted_ids)} embedded.")


if __name__ == "__main__":
    main()
