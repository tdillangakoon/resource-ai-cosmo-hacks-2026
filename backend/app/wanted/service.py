"""Wanted posts (spec 10.6): when a listing is approved, notify people whose open "I need..." post fits it."""

import logging
import uuid

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.client import GeminiClient
from app.ai.tasks import embed_wanted_in_session
from app.core.config import get_settings
from app.db.models import Listing, Notification, WantedPost
from app.notifications.service import notify
from app.search.ranking import haversine_km

log = logging.getLogger(__name__)
MAX_POSTS_SCANNED = 1000


def match_wanted(
    db: Session, listing: Listing, threshold: float | None = None, radius_km: float | None = None
) -> int:
    """Returns how many people were notified. Needs the listing's embedding; without one nothing matches."""
    if listing.embedding is None:
        return 0
    s = get_settings()
    threshold = s.wanted_match_threshold if threshold is None else threshold
    radius_km = s.wanted_match_radius_km if radius_km is None else radius_km
    lvec = np.asarray(listing.embedding, dtype=float)
    posts = db.scalars(
        select(WantedPost)
        .where(
            WantedPost.status == "open",
            WantedPost.embedding.is_not(None),
            WantedPost.user_id != listing.owner_id,
        )
        .order_by(WantedPost.created_at.desc())
        .limit(MAX_POSTS_SCANNED)
    ).all()
    notified = 0
    for post in posts:
        sim = float(np.dot(lvec, np.asarray(post.embedding, dtype=float)))  # unit vectors => cosine
        if sim < threshold:
            continue
        if None not in (post.lat, post.lng, listing.lat, listing.lng):
            if haversine_km(post.lat, post.lng, listing.lat, listing.lng) > radius_km:
                continue  # out of range
        seen = db.scalars(
            select(Notification.payload).where(
                Notification.user_id == post.user_id, Notification.type == "wanted_match"
            )
        ).all()
        if any(p.get("wanted_id") == str(post.id) and p.get("listing_id") == str(listing.id) for p in seen):
            continue
        notify(
            db,
            post.user_id,
            "wanted_match",
            {
                "wanted_id": str(post.id),
                "listing_id": str(listing.id),
                "title": listing.title,
                "wanted_text": post.text[:120],
                "similarity": round(sim, 3),
            },
        )
        notified += 1
    db.commit()
    return notified


def embed_wanted_task(session_factory: sessionmaker, post_id: uuid.UUID, client: GeminiClient) -> None:
    with session_factory() as db:
        if not embed_wanted_in_session(db, post_id, client):
            log.warning("wanted post %s not embedded; scripts.backfill_embeddings will retry", post_id)
