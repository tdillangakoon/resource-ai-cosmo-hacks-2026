"""Impact metrics (spec 10.8). Everything here is counted from completed exchanges and self-reported feedback.
No carbon figures: we have no documented conversion method."""

import uuid
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.constants import REFERENCE_PRICE_LKR
from app.db.models import (
    Community,
    ExchangeRequest,
    ExchangeStatus,
    Feedback,
    Listing,
    ListingStatus,
    Membership,
    MemberStatus,
    User,
)

NOTES = [
    "Items reused counts units in completed exchanges, confirmed by both people.",
    "Purchases avoided counts only exchanges where the recipient said they would otherwise have bought the item.",
    "Estimated savings = purchases avoided x the listing's unit price, or a placeholder category price. "
    "It is an estimate, not verified savings.",
    "No carbon-saving figures are claimed.",
]


def summary(db: Session, community_id: uuid.UUID | None) -> dict:
    done = [ExchangeRequest.status == ExchangeStatus.completed]
    scope = [Listing.community_id == community_id] if community_id else []

    rows = db.execute(
        select(
            Listing.category,
            Listing.unit_price_lkr,
            ExchangeRequest.quantity,
            ExchangeRequest.completed_at,
            Feedback.would_have_bought,
        )
        .join(Listing, Listing.id == ExchangeRequest.listing_id)
        .outerjoin(
            Feedback,
            (Feedback.exchange_id == ExchangeRequest.id) & (Feedback.user_id == ExchangeRequest.requester_id),
            )
        .where(*done, *scope)
    ).all()

    by_category: dict[str, int] = defaultdict(int)
    weekly: dict[str, int] = defaultdict(int)
    avoided = savings = reused = 0
    for category, unit_price, qty, completed_at, would_buy in rows:
        reused += qty
        by_category[category] += qty
        if completed_at:
            monday = (completed_at - timedelta(days=completed_at.weekday())).date().isoformat()
            weekly[monday] += qty
        if would_buy is True:
            avoided += qty
            savings += qty * (unit_price or REFERENCE_PRICE_LKR.get(category, 0))

    ever_listed = [
        Listing.approved_at.is_not(None),
        Listing.status.in_([ListingStatus.approved, ListingStatus.reserved, ListingStatus.completed]),
        *scope,
    ]
    approved_qty = (
            db.scalar(select(func.coalesce(func.sum(Listing.quantity_total), 0)).where(*ever_listed)) or 0
    )
    active = db.scalar(
        select(func.count())
        .select_from(Listing)
        .where(Listing.status == ListingStatus.approved, Listing.quantity_available > 0, *scope)
    )
    if community_id:
        members = db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.community_id == community_id, Membership.status == MemberStatus.approved)
        )
        name = db.scalar(select(Community.name).where(Community.id == community_id))
    else:
        members = db.scalar(select(func.count()).select_from(User))
        name = None

    return {
        "scope": {"community_id": community_id, "community": name},
        "items_reused": reused,
        "completed_exchanges": len(rows),
        "approved_quantity": approved_qty,
        "reuse_rate": round(min(reused / approved_qty, 1.0), 4) if approved_qty else None,
        "purchases_avoided": avoided,
        "estimated_savings": {"amount": savings, "currency": "LKR", "is_estimate": True},
        "active_listings": active,
        "members": members,
        "by_category": [
            {"category": k, "items": v} for k, v in sorted(by_category.items(), key=lambda kv: -kv[1])
        ],
        "weekly": [{"week": k, "items": v} for k, v in sorted(weekly.items())],
        "notes": NOTES,
    }