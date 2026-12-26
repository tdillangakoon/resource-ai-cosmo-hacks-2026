import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.communities.schemas import (
    CommunityCreate,
    CommunityOut,
    JoinIn,
    MemberDecision,
    MemberOut,
    MembershipOut,
    VerifyIn,
)
from app.core.audit import log_audit
from app.core.deps import get_current_user, get_optional_user, require_platform_admin
from app.core.permissions import (
    community_admin_ids,
    get_membership,
    is_community_admin,
    require_community_admin,
)
from app.core.ratelimit import rate_limit_user
from app.db.models import (
    Community,
    CommunityType,
    Listing,
    ListingStatus,
    MemberRole,
    Membership,
    MemberStatus,
    User,
    UserRole,
)
from app.db.session import get_db
from app.listings.schemas import ListingCard
from app.listings.service import cards_for
from app.notifications.service import notify, notify_many

router = APIRouter(prefix="/communities", tags=["communities"])


def _get_or_404(db: Session, community_id: uuid.UUID) -> Community:
    c = db.get(Community, community_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Community not found")
    return c


def _outs(db: Session, communities: list[Community], user: User | None) -> list[CommunityOut]:
    ids = [c.id for c in communities]
    counts = (
        dict(
            db.execute(
                select(Membership.community_id, func.count())
                .where(Membership.community_id.in_(ids), Membership.status == MemberStatus.approved)
                .group_by(Membership.community_id)
            ).all()
        )
        if ids
        else {}
    )
    mine = {}
    if user and ids:
        mine = {
            m.community_id: m
            for m in db.scalars(
                select(Membership).where(Membership.user_id == user.id, Membership.community_id.in_(ids))
            )
        }
    out = []
    for c in communities:
        m = mine.get(c.id)
        is_admin = bool(user) and (
            user.role == UserRole.platform_admin
            or (m is not None and m.role == MemberRole.admin and m.status == MemberStatus.approved)
        )
        out.append(
            CommunityOut(
                id=c.id,
                name=c.name,
                type=c.type.value,
                country=c.country,
                region=c.region,
                description=c.description,
                verified=c.verified,
                lat=c.lat,
                lng=c.lng,
                member_count=counts.get(c.id, 0),
                my_status=m.status.value if m else None,
                my_role=m.role.value if m else None,
                join_code=c.join_code if is_admin else None,
            )
        )
    return out


@router.get("", response_model=list[CommunityOut])
def list_communities(
    type: CommunityType | None = None,
    q: str | None = Query(None, max_length=100),
    verified: bool | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    stmt = select(Community)
    if type:
        stmt = stmt.where(Community.type == type)
    if verified is not None:
        stmt = stmt.where(Community.verified.is_(verified))
    if q:
        stmt = stmt.where(Community.name.ilike(f"%{q.strip()}%"))
    rows = db.scalars(
        stmt.order_by(Community.verified.desc(), Community.name).limit(limit).offset(offset)
    ).all()
    return _outs(db, list(rows), user)


@router.post(
    "",
    response_model=CommunityOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_user("community-create", 5, 3600))],
)
def create_community(
    body: CommunityCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if body.type == "open" and user.role != UserRole.platform_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only platform admins can create the open community")
    c = Community(
        name=body.name.strip(),
        type=CommunityType(body.type),
        region=body.region,
        lat=body.lat,
        lng=body.lng,
        description=body.description,
        verified=user.role == UserRole.platform_admin,  # others wait for a platform admin to verify
        join_code=secrets.token_hex(3).upper() if body.type == "university" else None,
        created_by=user.id,
    )
    db.add(c)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A community with that name already exists") from None
    db.add(
        Membership(user_id=user.id, community_id=c.id, role=MemberRole.admin, status=MemberStatus.approved)
    )
    log_audit(db, user.id, "community", c.id, "created")
    db.commit()
    return _outs(db, [c], user)[0]


@router.get("/mine", response_model=list[MembershipOut])
def my_memberships(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Membership, Community.name)
        .join(Community, Community.id == Membership.community_id)
        .where(Membership.user_id == user.id)
        .order_by(Community.name)
    ).all()
    return [
        MembershipOut(
            community_id=m.community_id, community_name=name, status=m.status.value, role=m.role.value
        )
        for m, name in rows
    ]


@router.get("/{community_id}", response_model=CommunityOut)
def get_community(
    community_id: uuid.UUID, db: Session = Depends(get_db), user: User | None = Depends(get_optional_user)
):
    return _outs(db, [_get_or_404(db, community_id)], user)[0]


@router.post("/{community_id}/join", response_model=MembershipOut, status_code=status.HTTP_201_CREATED)
def join_community(
    community_id: uuid.UUID,
    body: JoinIn | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = _get_or_404(db, community_id)
    existing = get_membership(db, user.id, c.id)
    if existing:
        msg = {
            MemberStatus.approved: "You are already a member",
            MemberStatus.pending: "Your request is already pending",
            MemberStatus.rejected: "Your earlier request was declined; contact the community admin",
        }[existing.status]
        raise HTTPException(status.HTTP_409_CONFLICT, msg)

    code = (body.join_code or "").strip().upper() if body else ""
    approved = False
    if c.type == CommunityType.open:
        approved = True
    elif code:
        if c.type == CommunityType.university and c.join_code and secrets.compare_digest(code, c.join_code):
            approved = True
        else:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "That join code is not valid")

    m = Membership(
        user_id=user.id,
        community_id=c.id,
        status=MemberStatus.approved if approved else MemberStatus.pending,
    )
    db.add(m)
    db.flush()
    log_audit(
        db,
        user.id,
        "membership",
        m.id,
        "join_auto_approved" if approved else "join_requested",
        None,
        m.status.value,
    )
    if not approved:
        notify_many(
            db,
            community_admin_ids(db, c.id),
            "join_request",
            {"community_id": str(c.id), "community": c.name, "user_id": str(user.id), "name": user.full_name},
        )
    db.commit()
    return MembershipOut(community_id=c.id, community_name=c.name, status=m.status.value, role=m.role.value)


@router.get("/{community_id}/members", response_model=list[MemberOut])
def list_members(
    community_id: uuid.UUID,
    status_: MemberStatus = Query(MemberStatus.pending, alias="status"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_or_404(db, community_id)
    require_community_admin(db, user, community_id)
    rows = db.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.community_id == community_id, Membership.status == status_)
        .order_by(Membership.created_at)
    ).all()
    return [
        MemberOut(
            user_id=u.id,
            full_name=u.full_name,
            email=u.email,
            status=m.status.value,
            role=m.role.value,
            requested_at=m.created_at,
        )
        for m, u in rows
    ]


@router.patch("/{community_id}/members/{user_id}", response_model=MemberOut)
def decide_member(
    community_id: uuid.UUID,
    user_id: uuid.UUID,
    body: MemberDecision,
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = _get_or_404(db, community_id)
    require_community_admin(db, admin, community_id)
    m = get_membership(db, user_id, community_id)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Membership not found")
    if m.role == MemberRole.admin and body.status != "approved" and admin.role != UserRole.platform_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only a platform admin can remove a community admin")
    old = m.status.value
    m.status = MemberStatus(body.status)
    if body.role:
        m.role = MemberRole(body.role)
    log_audit(db, admin.id, "membership", m.id, f"member_{body.status}", old, body.status)
    notify(db, user_id, f"membership_{body.status}", {"community_id": str(c.id), "community": c.name})
    db.commit()
    u = db.get(User, user_id)
    return MemberOut(
        user_id=u.id,
        full_name=u.full_name,
        email=u.email,
        status=m.status.value,
        role=m.role.value,
        requested_at=m.created_at,
    )


@router.patch("/{community_id}/verify", response_model=CommunityOut)
def verify_community(
    community_id: uuid.UUID,
    body: VerifyIn,
    admin: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    c = _get_or_404(db, community_id)
    c.verified = body.verified
    log_audit(db, admin.id, "community", c.id, "verified" if body.verified else "unverified")
    db.commit()
    return _outs(db, [c], admin)[0]


@router.get("/{community_id}/listings", response_model=list[ListingCard])
def community_listings(
    community_id: uuid.UUID,
    status_: ListingStatus = Query(ListingStatus.pending, alias="status"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Admin approval queue (and review of any other status)."""
    _get_or_404(db, community_id)
    if not is_community_admin(db, user, community_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Community admin only")
    rows = db.scalars(
        select(Listing)
        .where(Listing.community_id == community_id, Listing.status == status_)
        .order_by(Listing.created_at)
        .limit(limit)
        .offset(offset)
    ).all()
    return cards_for(db, list(rows))
