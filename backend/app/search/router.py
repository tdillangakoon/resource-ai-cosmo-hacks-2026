import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.client import GeminiClient, get_ai_client
from app.ai.embeddings import embed_query
from app.core.config import get_settings
from app.core.deps import get_optional_user
from app.core.ratelimit import rate_limit
from app.db.models import Community, User
from app.db.session import get_db
from app.learning.context import build_context
from app.learning.service import choose_arm
from app.search.ranking import DEFAULT_WEIGHTS, PRESETS
from app.search.service import hybrid_search

router = APIRouter(prefix="/search", tags=["search"])


class SearchResult(BaseModel):
    listing_id: uuid.UUID
    title: str
    community: str
    area_name: str | None
    category: str
    condition: str
    listing_type: str
    price_label: str | None
    quantity_available: int
    image_url: str | None
    distance_km: float | None
    score: float
    reason: str


class SearchResponse(BaseModel):
    mode: str  # hybrid | keyword (AI unavailable, fell back) | browse (no query)
    strategy: str  # ranking preset used: "balanced" unless adaptive ranking is enabled
    decision_id: uuid.UUID | None = None  # pass to POST /exchanges so the outcome can teach the policy
    results: list[SearchResult]


@router.get("", response_model=SearchResponse, dependencies=[Depends(rate_limit("search", 60, 60))])
def search(
    q: str = Query("", max_length=200),
    lat: float | None = Query(None, ge=-90, le=90),
    lng: float | None = Query(None, ge=-180, le=180),
    radius: float | None = Query(None, gt=0, le=20000, description="km; omit for anywhere"),
    category: str | None = None,
    type: str | None = None,
    community_id: uuid.UUID | None = None,
    urgent: bool = Query(False, description="the person needs it soon; only used as a ranking context"),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    client: GeminiClient = Depends(get_ai_client),
    user: User | None = Depends(get_optional_user),
):
    vec = embed_query(client, q)  # None => keyword fallback
    weights, strategy, decision_id = DEFAULT_WEIGHTS, "balanced", None
    if get_settings().adaptive_ranking and q.strip():  # off by default; browse mode never adapts
        ctx = build_context(
            urgent=urgent, radius_km=radius, listing_type=type, category=category, now=datetime.now(UTC)
        )
        strategy, decision_id = choose_arm(db, ctx)
        weights = PRESETS[strategy]
        db.commit()
    mode, hits = hybrid_search(
        db,
        query=q,
        query_vec=vec,
        lat=lat,
        lng=lng,
        radius_km=radius,
        category=category,
        listing_type=type,
        community_id=community_id,
        exclude_owner_id=user.id if user else None,
        limit=limit,
        weights=weights,
    )
    rows = db.execute(
        select(Community.id, Community.name).where(Community.id.in_({h.listing.community_id for h in hits}))
    ).all()
    names = {cid: name for cid, name in rows}
    # Public response: area name only, never exact coordinates
    results = [
        SearchResult(
            listing_id=h.listing.id,
            title=h.listing.title,
            community=names.get(h.listing.community_id, ""),
            area_name=h.listing.area_name,
            category=h.listing.category,
            condition=h.listing.condition.value,
            listing_type=h.listing.listing_type.value,
            price_label=h.listing.price_label,
            quantity_available=h.listing.quantity_available,
            image_url=h.listing.images[0].image_url if h.listing.images else None,
            distance_km=h.distance_km,
            score=h.score,
            reason=h.reason,
        )
        for h in hits
    ]
    return SearchResponse(mode=mode, strategy=strategy, decision_id=decision_id, results=results)
