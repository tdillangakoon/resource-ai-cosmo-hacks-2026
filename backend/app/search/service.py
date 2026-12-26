"""Hybrid search (spec 10.3/10.4): pgvector semantic + Postgres full-text + distance, then rank.
Hard filters run in SQL first. PostgreSQL only (pgvector operators)."""

import math
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Listing, ListingStatus
from app.listings.service import completed_counts
from app.search.explain import build_reason
from app.search.ranking import DEFAULT_WEIGHTS, Weights, haversine_km, relevance, total_score

CANDIDATES_PER_SIGNAL = 50
TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass
class SearchHit:
    listing: Listing
    score: float
    distance_km: float | None
    reason: str


def _tokens(q: str) -> list[str]:
    return TOKEN_RE.findall(q.lower())[:12]


def _bounding_box(lat: float, lng: float, radius_km: float):
    dlat = radius_km / 111.0
    dlng = radius_km / (111.0 * max(math.cos(math.radians(lat)), 0.01))
    return lat - dlat, lat + dlat, lng - dlng, lng + dlng


def hybrid_search(
    db: Session,
    *,
    query: str,
    query_vec: list[float] | None,
    lat: float | None = None,
    lng: float | None = None,
    radius_km: float | None = None,
    category: str | None = None,
    listing_type: str | None = None,
    community_id: uuid.UUID | None = None,
    exclude_owner_id: uuid.UUID | None = None,
    limit: int = 20,
    weights: Weights = DEFAULT_WEIGHTS,
    now: datetime | None = None,
) -> tuple[str, list[SearchHit]]:
    """Returns (mode, hits). mode is 'hybrid', 'keyword' (AI fallback) or 'browse' (no query)."""
    now = now or datetime.now(UTC)

    # ---- hard constraints: never traded off against score ----
    where = [Listing.status == ListingStatus.approved, Listing.quantity_available > 0]
    if category:
        where.append(Listing.category == category)
    if listing_type:
        where.append(Listing.listing_type == listing_type)
    if community_id:
        where.append(Listing.community_id == community_id)
    if exclude_owner_id:
        where.append(Listing.owner_id != exclude_owner_id)
    located = lat is not None and lng is not None
    if located and radius_km is not None:
        s, n, w, e = _bounding_box(lat, lng, radius_km)
        where.append(Listing.lat.between(s, n) & Listing.lng.between(w, e))

    tokens = _tokens(query)
    sem: dict[uuid.UUID, float] = {}
    kw: dict[uuid.UUID, float] = {}
    pool: dict[uuid.UUID, Listing] = {}

    if query_vec is not None:
        dist = Listing.embedding.cosine_distance(query_vec)
        stmt = (
            select(Listing, (1 - dist).label("sim"))
            .where(*where, Listing.embedding.is_not(None))
            .order_by(dist)
            .limit(CANDIDATES_PER_SIGNAL)
            .options(selectinload(Listing.images))
        )
        for listing, sim in db.execute(stmt):
            pool[listing.id] = listing
            sem[listing.id] = float(sim)

    if tokens:
        tsv = func.to_tsvector("english", Listing.title + " " + Listing.description)
        tsq = func.to_tsquery("english", " | ".join(tokens))  # tokens are [a-z0-9] only: injection-safe
        rank = func.ts_rank(tsv, tsq, 32)  # 32 => rank / (rank + 1), already in 0..1
        stmt = (
            select(Listing, rank.label("rank"))
            .where(*where, tsv.op("@@")(tsq))
            .order_by(rank.desc())
            .limit(CANDIDATES_PER_SIGNAL)
            .options(selectinload(Listing.images))
        )
        for listing, r in db.execute(stmt):
            pool[listing.id] = listing
            kw[listing.id] = float(r)

    if not sem and not kw:
        if tokens:
            return ("hybrid" if query_vec is not None else "keyword"), []
        # no query at all: newest first
        stmt = (
            select(Listing)
            .where(*where)
            .order_by(Listing.created_at.desc())
            .limit(CANDIDATES_PER_SIGNAL)
            .options(selectinload(Listing.images))
        )
        pool = {x.id: x for x in db.scalars(stmt)}
        mode = "browse"
    else:
        mode = "hybrid" if query_vec is not None else "keyword"

    completed = completed_counts(db, {x.owner_id for x in pool.values()})  # owner trust, one query

    hits: list[SearchHit] = []
    for lid, listing in pool.items():
        d = None
        if located and listing.lat is not None and listing.lng is not None:
            d = haversine_km(lat, lng, listing.lat, listing.lng)
        if radius_km is not None and located and (d is None or d > radius_km):
            continue  # exact radius check after the cheap bounding box
        created = listing.created_at if listing.created_at.tzinfo else listing.created_at.replace(tzinfo=UTC)
        age_days = (now - created).total_seconds() / 86400
        rel = relevance(sem.get(lid), kw.get(lid)) if mode != "browse" else 0.0
        score = total_score(
            rel, d, listing.condition.value, age_days, completed.get(listing.owner_id, 0), weights
        )
        reason = build_reason(
            mode=mode,
            matched_semantic=lid in sem,
            matched_keyword=lid in kw,
            category=listing.category,
            distance_km=d,
            condition=listing.condition.value,
            quantity_available=listing.quantity_available,
            listing_type=listing.listing_type.value,
        )
        hits.append(SearchHit(listing, round(score, 4), None if d is None else round(d, 1), reason))

    hits.sort(key=lambda h: h.score, reverse=True)
    return mode, hits[:limit]
