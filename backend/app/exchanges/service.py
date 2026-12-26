"""Exchange lifecycle. Stock moves with ONE conditional UPDATE inside the transaction, so two accepts
can never claim the same units (spec section 4 and 8, design decision 2)."""

import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import case, select, update
from sqlalchemy.orm import Session

from app.core.audit import log_audit
from app.db.models import (
    BanditDecision,
    ExchangeRequest,
    ExchangeStatus,
    Feedback,
    Interaction,
    Listing,
    ListingStatus,
    User,
)
from app.learning.service import record_reward, reward_value, speed_score
from app.notifications.service import notify

ES = ExchangeStatus


def _locked_exchange(db: Session, exchange_id: uuid.UUID) -> ExchangeRequest:
    """Row lock (Postgres) serialises competing actions on the same exchange."""
    ex = db.get(ExchangeRequest, exchange_id, with_for_update=True, populate_existing=True)
    if ex is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Exchange not found")
    return ex


def get_visible_exchange(db: Session, exchange_id: uuid.UUID, user: User) -> tuple[ExchangeRequest, Listing]:
    ex = db.get(ExchangeRequest, exchange_id)
    listing = db.get(Listing, ex.listing_id) if ex else None
    if ex is None or user.id not in (ex.requester_id, listing.owner_id):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Exchange not found"
        )  # no leak of other people's exchanges
    return ex, listing


def create_request(
    db: Session,
    user: User,
    listing_id: uuid.UUID,
    quantity: int,
    message: str | None,
    decision_id: uuid.UUID | None,
) -> ExchangeRequest:
    listing = db.get(Listing, listing_id)
    if listing is None or listing.status != ListingStatus.approved:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Listing not found")
    if listing.owner_id == user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot request your own item")
    if quantity > listing.quantity_available:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Only {listing.quantity_available} available")
    active = db.scalar(
        select(ExchangeRequest.id).where(
            ExchangeRequest.listing_id == listing.id,
            ExchangeRequest.requester_id == user.id,
            ExchangeRequest.status.in_([ES.pending, ES.accepted]),
        )
    )
    if active:
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have an open request for this item")
    if decision_id is not None and db.get(BanditDecision, decision_id) is None:
        decision_id = None
    ex = ExchangeRequest(
        listing_id=listing.id,
        requester_id=user.id,
        quantity=quantity,
        message=(message or "").strip() or None,
        decision_id=decision_id,
    )
    db.add(ex)
    db.flush()
    log_audit(db, user.id, "exchange", ex.id, "requested", None, ES.pending.value)
    db.add(Interaction(user_id=user.id, event_type="requested", event_data={"listing_id": str(listing.id)}))
    notify(
        db,
        listing.owner_id,
        "exchange_requested",
        {
            "exchange_id": str(ex.id),
            "listing_id": str(listing.id),
            "title": listing.title,
            "by": user.full_name,
        },
    )
    db.commit()
    return ex


def accept(db: Session, exchange_id: uuid.UUID, actor: User) -> ExchangeRequest:
    ex = _locked_exchange(db, exchange_id)
    listing = db.get(Listing, ex.listing_id)
    if actor.id not in (listing.owner_id, ex.requester_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Exchange not found")  # strangers learn nothing
    if actor.id != listing.owner_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner can accept")
    if ex.status != ES.pending:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Request is already {ex.status.value}")
    # Atomic reservation: succeeds only if enough stock is still free right now
    reserved = db.execute(
        update(Listing)
        .where(
            Listing.id == listing.id,
            Listing.status == ListingStatus.approved,
            Listing.quantity_available >= ex.quantity,
        )
        .values(quantity_available=Listing.quantity_available - ex.quantity)
        .execution_options(synchronize_session=False)
    )
    if reserved.rowcount != 1:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Not enough stock left to accept this request")
    db.execute(
        update(Listing)
        .where(
            Listing.id == listing.id,
            Listing.quantity_available == 0,
            Listing.status == ListingStatus.approved,
        )
        .values(status=ListingStatus.reserved)
        .execution_options(synchronize_session=False)
    )
    ex.status = ES.accepted
    log_audit(db, actor.id, "exchange", ex.id, "accepted", ES.pending.value, ES.accepted.value)
    notify(db, ex.requester_id, "exchange_accepted", {"exchange_id": str(ex.id), "title": listing.title})
    db.commit()
    return ex


def reject(db: Session, exchange_id: uuid.UUID, actor: User) -> ExchangeRequest:
    ex = _locked_exchange(db, exchange_id)
    listing = db.get(Listing, ex.listing_id)
    if actor.id not in (listing.owner_id, ex.requester_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Exchange not found")  # strangers learn nothing
    if actor.id != listing.owner_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner can reject")
    if ex.status != ES.pending:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Request is already {ex.status.value}")
    ex.status = ES.rejected
    log_audit(db, actor.id, "exchange", ex.id, "rejected", ES.pending.value, ES.rejected.value)
    notify(db, ex.requester_id, "exchange_rejected", {"exchange_id": str(ex.id), "title": listing.title})
    record_reward(db, ex.decision_id, 0.0, "rejected")
    db.commit()
    return ex


def _release_stock(db: Session, listing_id: uuid.UUID, quantity: int) -> None:
    db.execute(
        update(Listing)
        .where(Listing.id == listing_id)
        .values(
            quantity_available=Listing.quantity_available + quantity,
            status=case(
                (Listing.status == ListingStatus.reserved, ListingStatus.approved), else_=Listing.status
            ),
        )
        .execution_options(synchronize_session=False)
    )


def cancel(db: Session, exchange_id: uuid.UUID, actor: User, reason: str = "cancelled") -> ExchangeRequest:
    ex = _locked_exchange(db, exchange_id)
    listing = db.get(Listing, ex.listing_id)
    is_requester, is_owner = actor.id == ex.requester_id, actor.id == listing.owner_id
    if not (is_requester or is_owner):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Exchange not found")
    if ex.status not in (ES.pending, ES.accepted):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Request is already {ex.status.value}")
    if is_owner and not is_requester and ex.status == ES.pending:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Use reject for a pending request")
    was = ex.status
    if was == ES.accepted:
        _release_stock(db, listing.id, ex.quantity)
    ex.status = ES.cancelled
    log_audit(db, actor.id, "exchange", ex.id, reason, was.value, ES.cancelled.value)
    other = listing.owner_id if is_requester else ex.requester_id
    notify(db, other, "exchange_cancelled", {"exchange_id": str(ex.id), "title": listing.title})
    if was == ES.accepted:
        record_reward(db, ex.decision_id, 0.0, "cancelled")
    db.commit()
    return ex


def confirm_completion(db: Session, exchange_id: uuid.UUID, actor: User) -> ExchangeRequest:
    ex = _locked_exchange(db, exchange_id)
    listing = db.get(Listing, ex.listing_id)
    is_requester, is_owner = actor.id == ex.requester_id, actor.id == listing.owner_id
    if not (is_requester or is_owner):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Exchange not found")
    if ex.status != ES.accepted:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only an accepted exchange can be completed")
    if is_owner:
        ex.owner_confirmed = True
    if is_requester:
        ex.requester_confirmed = True
    other = ex.requester_id if is_owner else listing.owner_id
    if ex.owner_confirmed and ex.requester_confirmed:
        ex.status = ES.completed
        ex.completed_at = datetime.now(UTC)
        log_audit(db, actor.id, "exchange", ex.id, "completed", ES.accepted.value, ES.completed.value)
        still_open = db.scalar(
            select(ExchangeRequest.id).where(
                ExchangeRequest.listing_id == listing.id,
                ExchangeRequest.id != ex.id,
                ExchangeRequest.status.in_([ES.pending, ES.accepted]),
            )
        )
        if listing.quantity_available == 0 and not still_open:
            db.execute(
                update(Listing)
                .where(Listing.id == listing.id, Listing.status == ListingStatus.reserved)
                .values(status=ListingStatus.completed)
                .execution_options(synchronize_session=False)
            )
        notify(db, other, "exchange_completed", {"exchange_id": str(ex.id), "title": listing.title})
    else:
        notify(db, other, "exchange_confirm_needed", {"exchange_id": str(ex.id), "title": listing.title})
    db.commit()
    return ex


def add_feedback(
    db: Session,
    exchange_id: uuid.UUID,
    actor: User,
    usefulness: int,
    would_have_bought: bool | None,
    comment: str | None,
) -> Feedback:
    ex = _locked_exchange(db, exchange_id)
    if actor.id != ex.requester_id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Only the person who received the item can leave feedback"
        )
    if ex.status != ES.completed:
        raise HTTPException(status.HTTP_409_CONFLICT, "Feedback opens once the exchange is completed")
    if db.scalar(select(Feedback.id).where(Feedback.exchange_id == ex.id, Feedback.user_id == actor.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "You already left feedback")
    fb = Feedback(
        exchange_id=ex.id,
        user_id=actor.id,
        usefulness=usefulness,
        would_have_bought=would_have_bought,
        comment=(comment or "").strip() or None,
    )
    db.add(fb)
    speed = speed_score(_aware(ex.created_at), _aware(ex.completed_at))
    record_reward(db, ex.decision_id, reward_value(True, usefulness, speed), "completed")
    db.commit()
    return fb


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def cancel_all_for_listing(
    db: Session, listing: Listing, actor: User, include_accepted: bool, reason: str
) -> int:
    """Used when a listing is deactivated. Stock is irrelevant afterwards, so no release."""
    statuses = [ES.pending, ES.accepted] if include_accepted else [ES.pending]
    rows = db.scalars(
        select(ExchangeRequest).where(
            ExchangeRequest.listing_id == listing.id, ExchangeRequest.status.in_(statuses)
        )
    ).all()
    for ex in rows:
        old = ex.status
        ex.status = ES.cancelled
        log_audit(db, actor.id, "exchange", ex.id, reason, old.value, ES.cancelled.value)
        notify(db, ex.requester_id, "exchange_cancelled", {"exchange_id": str(ex.id), "title": listing.title})
        record_reward(db, ex.decision_id, 0.0, "cancelled")
    return len(rows)
