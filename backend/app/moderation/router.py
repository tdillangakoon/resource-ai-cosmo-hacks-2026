import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import log_audit
from app.core.deps import get_current_user, require_platform_admin
from app.core.permissions import community_admin_ids, is_community_admin
from app.core.ratelimit import rate_limit_user
from app.db.models import (
    Community,
    ExchangeRequest,
    Listing,
    ListingStatus,
    MemberRole,
    Membership,
    MemberStatus,
    Report,
    User,
    UserRole,
)
from app.db.session import get_db
from app.listings.service import can_view, deactivate
from app.notifications.service import notify, notify_many

router = APIRouter(tags=["moderation"])


class ReportIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class ReportDecision(BaseModel):
    status: Literal["dismissed", "actioned"]  # actioned = the listing is removed
    note: str | None = Field(default=None, max_length=500)


class ReportOut(BaseModel):
    id: uuid.UUID
    status: str
    reason: str
    created_at: datetime
    listing_id: uuid.UUID
    listing_title: str
    listing_status: str
    community: str
    reporter: str


@router.post(
    "/listings/{listing_id}/report",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_user("report", 10, 3600))],
)
def report_listing(
    listing_id: uuid.UUID,
    body: ReportIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    x = db.get(Listing, listing_id)
    if x is None or not can_view(db, x, user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Listing not found")
    if x.owner_id == user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot report your own listing")
    r = Report(listing_id=x.id, reporter_id=user.id, reason=body.reason.strip())
    db.add(r)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You already reported this listing") from None
    log_audit(db, user.id, "report", r.id, "reported", None, "open")
    notify_many(
        db,
        community_admin_ids(db, x.community_id),
        "listing_reported",
        {"listing_id": str(x.id), "title": x.title},
    )
    db.commit()
    return {"ok": True}


def _scope(db: Session, user: User):
    """Platform admins see every report; community admins see reports on their own communities' listings."""
    if user.role == UserRole.platform_admin:
        return None
    ids = list(
        db.scalars(
            select(Membership.community_id).where(
                Membership.user_id == user.id,
                Membership.role == MemberRole.admin,
                Membership.status == MemberStatus.approved,
            )
        )
    )
    if not ids:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins only")
    return ids


@router.get("/admin/reports", response_model=list[ReportOut])
def list_reports(
    status_: str = Query("open", alias="status", pattern="^(open|dismissed|actioned)$"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope = _scope(db, user)
    stmt = (
        select(Report, Listing, Community.name, User.full_name)
        .join(Listing, Listing.id == Report.listing_id)
        .join(Community, Community.id == Listing.community_id)
        .join(User, User.id == Report.reporter_id)
        .where(Report.status == status_)
    )
    if scope is not None:
        stmt = stmt.where(Listing.community_id.in_(scope))
    rows = db.execute(stmt.order_by(Report.created_at).limit(limit).offset(offset)).all()
    return [
        ReportOut(
            id=r.id,
            status=r.status,
            reason=r.reason,
            created_at=r.created_at,
            listing_id=x.id,
            listing_title=x.title,
            listing_status=x.status.value,
            community=cname,
            reporter=rname,
        )
        for r, x, cname, rname in rows
    ]


@router.patch("/admin/reports/{report_id}", response_model=ReportOut)
def decide_report(
    report_id: uuid.UUID,
    body: ReportDecision,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    r = db.get(Report, report_id)
    x = db.get(Listing, r.listing_id) if r else None
    if r is None or not is_community_admin(db, user, x.community_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    if r.status != "open":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Report is already {r.status}")
    if body.status == "actioned" and x.status not in (ListingStatus.deactivated, ListingStatus.completed):
        deactivate(db, x, user, "removed_after_report", force=True)
    r.status = body.status
    log_audit(db, user.id, "report", r.id, body.status, "open", body.status)
    notify(db, r.reporter_id, "report_resolved", {"report_id": str(r.id), "outcome": body.status})
    db.commit()
    c = db.get(Community, x.community_id)
    reporter = db.get(User, r.reporter_id)
    return ReportOut(
        id=r.id,
        status=r.status,
        reason=r.reason,
        created_at=r.created_at,
        listing_id=x.id,
        listing_title=x.title,
        listing_status=x.status.value,
        community=c.name,
        reporter=reporter.full_name,
    )


@router.get("/admin/stats")
def platform_stats(_: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    def by(col, model):
        return {
            k.value if hasattr(k, "value") else k: n
            for k, n in db.execute(select(col, func.count()).select_from(model).group_by(col))
        }

    return {
        "users": db.scalar(select(func.count()).select_from(User)),
        "communities": by(Community.verified, Community),  # {True: n, False: n}
        "listings_by_status": by(Listing.status, Listing),
        "exchanges_by_status": by(ExchangeRequest.status, ExchangeRequest),
        "open_reports": db.scalar(select(func.count()).select_from(Report).where(Report.status == "open")),
        "unverified_communities": db.scalar(
            select(func.count()).select_from(Community).where(Community.verified.is_(False))
        ),
    }
