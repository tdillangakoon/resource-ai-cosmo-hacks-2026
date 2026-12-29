import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import log_audit
from app.core.permissions import community_admin_ids, is_community_admin
from app.db.models import (
    AuditLog,
    Community,
    ExchangeRequest,
    ExchangeStatus,
    Listing,
    ListingImage,
    ListingStatus,
    User,
)
from app.exchanges.service import cancel_all_for_listing
from app.listings.schemas import CommunityBadge, ListingCard
from app.notifications.service import notify, notify_many

TRUSTED_MIN_COMPLETED = 3


def completed_counts(db: Session, owner_ids) -> dict[uuid.UUID, int]:
    """Completed exchanges per listing owner (spec: the trust signal shown on listings)."""
    ids = set(owner_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(Listing.owner_id, func.count(ExchangeRequest.id))
        .join(ExchangeRequest, ExchangeRequest.listing_id == Listing.id)
        .where(ExchangeRequest.status == ExchangeStatus.completed, Listing.owner_id.in_(ids))
        .group_by(Listing.owner_id)
    ).all()
    return {oid: n for oid, n in rows}


def is_trusted_owner(db: Session, user_id: uuid.UUID) -> bool:
    """P1 auto-approval: 3+ completed exchanges and never had a listing rejected."""
    if completed_counts(db, [user_id]).get(user_id, 0) < TRUSTED_MIN_COMPLETED:
        return False
    rejections = db.scalar(
        select(func.count(AuditLog.id))
        .join(Listing, Listing.id == AuditLog.entity_id)
        .where(AuditLog.entity_type == "listing", AuditLog.action == "rejected", Listing.owner_id == user_id)
    )
    return rejections == 0


def cards_for(db: Session, listings: list[Listing]) -> list[ListingCard]:
    if not listings:
        return []
    lids = [x.id for x in listings]
    first_image: dict[uuid.UUID, str] = {}
    for img in db.scalars(
        select(ListingImage).where(ListingImage.listing_id.in_(lids)).order_by(ListingImage.position)
    ):
        first_image.setdefault(img.listing_id, img.image_url)
    comms = {
        c.id: c
        for c in db.scalars(select(Community).where(Community.id.in_({x.community_id for x in listings})))
    }
    return [
        ListingCard(
            id=x.id,
            title=x.title,
            category=x.category,
            condition=x.condition.value,
            listing_type=x.listing_type.value,
            price_label=x.price_label,
            unit_price_lkr=x.unit_price_lkr,
            quantity_available=x.quantity_available,
            area_name=x.area_name,
            status=x.status.value,
            created_at=x.created_at,
            image_url=first_image.get(x.id),
            community=CommunityBadge(
                id=x.community_id,
                name=comms[x.community_id].name,
                type=comms[x.community_id].type.value,
                verified=comms[x.community_id].verified,
            ),
        )
        for x in listings
    ]


def can_view(db: Session, listing: Listing, user: User | None) -> bool:
    """Only approved listings are public; pending/rejected etc. are owner + admin, and requesters keep access."""
    if listing.status == ListingStatus.approved:
        return True
    if user is None:
        return False
    if listing.owner_id == user.id or is_community_admin(db, user, listing.community_id):
        return True
    return bool(
        db.scalar(
            select(ExchangeRequest.id).where(
                ExchangeRequest.listing_id == listing.id, ExchangeRequest.requester_id == user.id
            )
        )
    )


def resubmit(db: Session, listing: Listing, actor: User, reason: str) -> None:
    """Material edits send an approved/rejected listing back to the admin queue."""
    old = listing.status.value
    listing.status = ListingStatus.pending
    listing.approved_by = None
    listing.approved_at = None
    listing.review_note = None
    listing.embedding = None  # stale until re-approved
    log_audit(db, actor.id, "listing", listing.id, reason, old, ListingStatus.pending.value)
    notify_many(
        db,
        community_admin_ids(db, listing.community_id),
        "listing_pending",
        {"listing_id": str(listing.id), "title": listing.title},
    )


def deactivate(db: Session, listing: Listing, actor: User, reason: str, force: bool) -> None:
    """Owner removal (blocked while accepted exchanges exist) or admin removal (force: cancels them)."""
    if listing.status in (ListingStatus.deactivated, ListingStatus.completed):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Listing is already {listing.status.value}")
    accepted = db.scalar(
        select(ExchangeRequest.id).where(
            ExchangeRequest.listing_id == listing.id, ExchangeRequest.status == ExchangeStatus.accepted
        )
    )
    if accepted and not force:
        raise HTTPException(status.HTTP_409_CONFLICT, "Complete or cancel the accepted exchanges first")
    cancel_all_for_listing(db, listing, actor, include_accepted=force, reason=reason)
    old = listing.status.value
    listing.status = ListingStatus.deactivated
    log_audit(db, actor.id, "listing", listing.id, reason, old, ListingStatus.deactivated.value)
    if listing.owner_id != actor.id:
        notify(
            db, listing.owner_id, "listing_removed", {"listing_id": str(listing.id), "title": listing.title}
        )
