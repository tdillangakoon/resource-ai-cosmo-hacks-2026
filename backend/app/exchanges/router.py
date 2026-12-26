import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.ratelimit import rate_limit_user
from app.db.models import ExchangeRequest, ExchangeStatus, Feedback, Listing, ListingImage, User
from app.db.session import get_db
from app.exchanges import service
from app.exchanges.schemas import Contact, ExchangeCreate, ExchangeOut, FeedbackIn, ListingRef, Person

router = APIRouter(prefix="/exchanges", tags=["exchanges"])


def _outs(db: Session, rows: list[ExchangeRequest], me: User) -> list[ExchangeOut]:
    if not rows:
        return []
    listings = {
        x.id: x for x in db.scalars(select(Listing).where(Listing.id.in_({r.listing_id for r in rows})))
    }
    user_ids = {r.requester_id for r in rows} | {x.owner_id for x in listings.values()}
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids)))}
    images: dict[uuid.UUID, str] = {}
    for img in db.scalars(
        select(ListingImage)
        .where(ListingImage.listing_id.in_(listings.keys()))
        .order_by(ListingImage.position)
    ):
        images.setdefault(img.listing_id, img.image_url)
    given = set(
        db.scalars(select(Feedback.exchange_id).where(Feedback.exchange_id.in_([r.id for r in rows])))
    )
    out = []
    for r in rows:
        x = listings[r.listing_id]
        requester, owner = users[r.requester_id], users[x.owner_id]
        role = "requester" if me.id == requester.id else "owner"
        contact = None
        if r.status in (ExchangeStatus.accepted, ExchangeStatus.completed):  # never before acceptance
            other = owner if role == "requester" else requester
            contact = Contact(name=other.full_name, phone=other.phone, email=other.email)
        out.append(
            ExchangeOut(
                id=r.id,
                status=r.status.value,
                quantity=r.quantity,
                message=r.message,
                created_at=r.created_at,
                completed_at=r.completed_at,
                my_role=role,
                listing=ListingRef(id=x.id, title=x.title, image_url=images.get(x.id), area_name=x.area_name),
                requester=Person(id=requester.id, name=requester.full_name),
                owner=Person(id=owner.id, name=owner.full_name),
                owner_confirmed=r.owner_confirmed,
                requester_confirmed=r.requester_confirmed,
                contact=contact,
                feedback_given=r.id in given,
            )
        )
    return out


def _one(db: Session, exchange_id: uuid.UUID, me: User) -> ExchangeOut:
    ex, _ = service.get_visible_exchange(db, exchange_id, me)
    db.refresh(ex)
    return _outs(db, [ex], me)[0]


@router.post(
    "",
    response_model=ExchangeOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_user("exchange-create", 30, 3600))],
)
def request_item(body: ExchangeCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ex = service.create_request(db, user, body.listing_id, body.quantity, body.message, body.decision_id)
    return _outs(db, [ex], user)[0]


@router.get("", response_model=list[ExchangeOut])
def my_exchanges(
    role: Literal["requester", "owner", "all"] = "all",
    status_: ExchangeStatus | None = Query(None, alias="status"),
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(ExchangeRequest).join(Listing, Listing.id == ExchangeRequest.listing_id)
    mine_as_requester, mine_as_owner = ExchangeRequest.requester_id == user.id, Listing.owner_id == user.id
    stmt = stmt.where(
        mine_as_requester
        if role == "requester"
        else mine_as_owner
        if role == "owner"
        else or_(mine_as_requester, mine_as_owner)
    )
    if status_:
        stmt = stmt.where(ExchangeRequest.status == status_)
    rows = db.scalars(stmt.order_by(ExchangeRequest.created_at.desc()).limit(limit).offset(offset)).all()
    return _outs(db, list(rows), user)


@router.get("/{exchange_id}", response_model=ExchangeOut)
def get_exchange(
    exchange_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return _one(db, exchange_id, user)


@router.post("/{exchange_id}/accept", response_model=ExchangeOut)
def accept(exchange_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    service.accept(db, exchange_id, user)
    return _one(db, exchange_id, user)


@router.post("/{exchange_id}/reject", response_model=ExchangeOut)
def reject(exchange_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    service.reject(db, exchange_id, user)
    return _one(db, exchange_id, user)


@router.post("/{exchange_id}/cancel", response_model=ExchangeOut)
def cancel(exchange_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    service.cancel(db, exchange_id, user)
    return _one(db, exchange_id, user)


@router.post("/{exchange_id}/complete", response_model=ExchangeOut)
def complete(exchange_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Each side calls this once the handover happened; the exchange completes when both have."""
    service.confirm_completion(db, exchange_id, user)
    return _one(db, exchange_id, user)


@router.post("/{exchange_id}/feedback", response_model=ExchangeOut, status_code=status.HTTP_201_CREATED)
def feedback(
    exchange_id: uuid.UUID,
    body: FeedbackIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service.get_visible_exchange(db, exchange_id, user)  # 404 for strangers before anything else
    service.add_feedback(db, exchange_id, user, body.usefulness, body.would_have_bought, body.comment)
    return _one(db, exchange_id, user)
