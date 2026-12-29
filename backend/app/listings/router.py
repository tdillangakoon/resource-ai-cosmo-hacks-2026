import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.client import GeminiClient, get_ai_client
from app.core.audit import log_audit
from app.core.config import get_settings
from app.core.deps import get_current_user, get_optional_user
from app.core.images import MAX_IMAGE_BYTES, sanitize_image, validate_upload
from app.core.permissions import (
    community_admin_ids,
    is_approved_member,
    is_community_admin,
    require_community_admin,
)
from app.core.ratelimit import rate_limit_user
from app.core.storage import Storage, get_storage
from app.db.models import (
    Community,
    Condition,
    Listing,
    ListingImage,
    ListingStatus,
    ListingType,
    User,
)
from app.db.session import get_db
from app.listings.schemas import (
    ApprovalIn,
    ImageOut,
    ListingCard,
    ListingCreate,
    ListingDetail,
    ListingUpdate,
    Location,
    OwnerInfo,
)
from app.listings.service import (
    TRUSTED_MIN_COMPLETED,  # noqa: F401  (re-exported for docs)
    can_view,
    cards_for,
    completed_counts,
    deactivate,
    is_trusted_owner,
    resubmit,
)
from app.listings.tasks import post_approval
from app.notifications.service import notify, notify_many

router = APIRouter(prefix="/listings", tags=["listings"])

CONTENT_FIELDS = ("title", "description", "category", "condition", "listing_type")
EDITABLE_STATUSES = (ListingStatus.pending, ListingStatus.approved, ListingStatus.rejected)


def _sessions(db: Session) -> sessionmaker:
    """Background tasks must not reuse the request's session; give them one on the same engine."""
    return sessionmaker(bind=db.get_bind(), autoflush=False, expire_on_commit=False)


def _get_or_404(db: Session, listing_id: uuid.UUID) -> Listing:
    x = db.get(Listing, listing_id)
    if x is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Listing not found")
    return x


def _own(db: Session, listing_id: uuid.UUID, user: User) -> Listing:
    x = _get_or_404(db, listing_id)
    if x.owner_id != user.id:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Listing not found"
        )  # don't reveal other people's drafts
    return x


@router.get("", response_model=list[ListingCard])
def browse(
    category: str | None = None,
    type: ListingType | None = None,
    condition: Condition | None = None,
    community_id: uuid.UUID | None = None,
    limit: int = Query(24, ge=1, le=50),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Public browse: approved listings only, newest first. For near-me and meaning-based search use /search."""
    stmt = select(Listing).where(Listing.status == ListingStatus.approved, Listing.quantity_available > 0)
    if category:
        stmt = stmt.where(Listing.category == category)
    if type:
        stmt = stmt.where(Listing.listing_type == type)
    if condition:
        stmt = stmt.where(Listing.condition == condition)
    if community_id:
        stmt = stmt.where(Listing.community_id == community_id)
    rows = db.scalars(stmt.order_by(Listing.created_at.desc()).limit(limit).offset(offset)).all()
    return cards_for(db, list(rows))


@router.get("/mine", response_model=list[ListingCard])
def my_listings(
    status_: ListingStatus | None = Query(None, alias="status"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Listing).where(Listing.owner_id == user.id)
    if status_:
        stmt = stmt.where(Listing.status == status_)
    return cards_for(db, list(db.scalars(stmt.order_by(Listing.created_at.desc())).all()))


@router.post(
    "",
    response_model=ListingDetail,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_user("listing-create", 20, 3600))],
)
def create_listing(
    body: ListingCreate,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: GeminiClient = Depends(get_ai_client),
):
    if db.get(Community, body.community_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Community not found")
    if not is_approved_member(db, user.id, body.community_id):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Join this community (and get approved) before listing items"
        )
    auto = is_trusted_owner(db, user.id)
    x = Listing(
        owner_id=user.id,
        community_id=body.community_id,
        title=body.title,
        description=body.description.strip(),
        category=body.category,
        condition=Condition(body.condition),
        quantity_total=body.quantity,
        quantity_available=body.quantity,
        listing_type=ListingType(body.listing_type),
        price_label=body.price_label,
        unit_price_lkr=body.unit_price_lkr,
        lat=body.lat,
        lng=body.lng,
        area_name=body.area_name,
        status=ListingStatus.approved if auto else ListingStatus.pending,
        approved_at=datetime.now(UTC) if auto else None,
        approved_by=user.id if auto else None,
    )
    db.add(x)
    db.flush()
    if auto:
        log_audit(db, user.id, "listing", x.id, "auto_approved", None, "approved")
    else:
        log_audit(db, user.id, "listing", x.id, "created", None, "pending")
        notify_many(
            db,
            community_admin_ids(db, x.community_id),
            "listing_pending",
            {"listing_id": str(x.id), "title": x.title},
        )
    db.commit()
    if auto:
        background.add_task(post_approval, _sessions(db), x.id, client)
    return _detail(db, x, user)


def _detail(db: Session, x: Listing, user: User | None) -> ListingDetail:
    card = cards_for(db, [x])[0]
    owner = db.get(User, x.owner_id)
    first = owner.full_name.split()[0]
    initial = f" {owner.full_name.split()[-1][0]}." if len(owner.full_name.split()) > 1 else ""
    privileged = user is not None and (x.owner_id == user.id or is_community_admin(db, user, x.community_id))
    images = db.scalars(
        select(ListingImage).where(ListingImage.listing_id == x.id).order_by(ListingImage.position)
    ).all()
    return ListingDetail(
        **card.model_dump(),
        description=x.description,
        quantity_total=x.quantity_total,
        images=[ImageOut(id=i.id, url=i.image_url, position=i.position) for i in images],
        owner=OwnerInfo(
            name=first + initial, completed_exchanges=completed_counts(db, [x.owner_id]).get(x.owner_id, 0)
        ),
        is_owner=user is not None and x.owner_id == user.id,
        location=Location(lat=x.lat, lng=x.lng) if privileged and x.lat is not None else None,
        review_note=x.review_note if privileged else None,
    )


@router.get("/{listing_id}", response_model=ListingDetail)
def get_listing(
    listing_id: uuid.UUID, db: Session = Depends(get_db), user: User | None = Depends(get_optional_user)
):
    x = _get_or_404(db, listing_id)
    if not can_view(db, x, user):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Listing not found"
        )  # pending items look non-existent to the public
    return _detail(db, x, user)


@router.patch("/{listing_id}", response_model=ListingDetail)
def update_listing(
    listing_id: uuid.UUID,
    body: ListingUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    x = _own(db, listing_id, user)
    if x.status not in EDITABLE_STATUSES:
        raise HTTPException(status.HTTP_409_CONFLICT, f"A {x.status.value} listing cannot be edited")
    data = body.model_dump(exclude_unset=True)

    if "quantity" in data:
        reserved = x.quantity_total - x.quantity_available
        new_total = data.pop("quantity")
        if new_total is None or new_total < reserved:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{reserved} units are already reserved")
        x.quantity_total, x.quantity_available = new_total, new_total - reserved

    new_type = data.get("listing_type", x.listing_type.value)
    if new_type == "sell":
        price = data["price_label"] if "price_label" in data else x.price_label
        if not (price or "").strip():
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "A price label is required for items for sale"
            )
    else:
        data["price_label"] = None
        data["unit_price_lkr"] = None
    lat = data["lat"] if "lat" in data else x.lat
    lng = data["lng"] if "lng" in data else x.lng
    if (lat is None) != (lng is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Give both lat and lng, or neither")

    content_changed = False
    for field, value in data.items():
        if field in ("condition", "listing_type") and value is not None:
            value = Condition(value) if field == "condition" else ListingType(value)
        if field in CONTENT_FIELDS and getattr(x, field) != value:
            content_changed = True
        if field in ("title", "description") and isinstance(value, str):
            value = value.strip()
        setattr(x, field, value)
    if content_changed and x.status in (ListingStatus.approved, ListingStatus.rejected):
        resubmit(db, x, user, "edited_resubmitted")
    db.commit()
    return _detail(db, x, user)


@router.delete("/{listing_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_listing(
    listing_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Owner deactivates their own listing; community/platform admins can remove any listing in their scope."""
    x = _get_or_404(db, listing_id)
    admin = is_community_admin(db, user, x.community_id)
    if x.owner_id != user.id and not admin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Listing not found")
    deactivate(
        db, x, user, "deactivated_by_admin" if admin and x.owner_id != user.id else "deactivated", force=admin
    )
    db.commit()


@router.patch("/{listing_id}/approval", response_model=ListingDetail)
def decide_listing(
    listing_id: uuid.UUID,
    body: ApprovalIn,
    background: BackgroundTasks,
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: GeminiClient = Depends(get_ai_client),
):
    x = _get_or_404(db, listing_id)
    require_community_admin(db, admin, x.community_id)
    if x.status != ListingStatus.pending:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Listing is {x.status.value}, not pending")
    x.status = ListingStatus(body.status)
    x.review_note = (body.note or "").strip() or None
    if body.status == "approved":
        x.approved_by, x.approved_at = admin.id, datetime.now(UTC)
        notify(db, x.owner_id, "listing_approved", {"listing_id": str(x.id), "title": x.title})
    else:
        notify(
            db,
            x.owner_id,
            "listing_rejected",
            {"listing_id": str(x.id), "title": x.title, "note": x.review_note},
        )
    log_audit(db, admin.id, "listing", x.id, body.status, "pending", body.status)
    db.commit()
    if body.status == "approved":
        background.add_task(
            post_approval, _sessions(db), x.id, client
        )  # embedding + wanted matching, off the request path
    return _detail(db, x, admin)


@router.post(
    "/{listing_id}/images",
    response_model=ImageOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_user("upload", 30, 3600))],
)
async def upload_image(
    listing_id: uuid.UUID,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: Storage = Depends(get_storage),
):
    x = _own(db, listing_id, user)
    if x.status not in EDITABLE_STATUSES:
        raise HTTPException(status.HTTP_409_CONFLICT, f"A {x.status.value} listing cannot be edited")
    existing = db.scalars(select(ListingImage).where(ListingImage.listing_id == x.id)).all()
    if len(existing) >= get_settings().max_images_per_listing:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"At most {get_settings().max_images_per_listing} images per listing"
        )
    data = await file.read(MAX_IMAGE_BYTES + 1)
    validate_upload(data, file.content_type)
    url = storage.save(sanitize_image(data))  # re-encoded: EXIF/GPS is gone
    img = ListingImage(
        listing_id=x.id, image_url=url, position=max((i.position for i in existing), default=-1) + 1
    )
    db.add(img)
    if x.status == ListingStatus.approved:
        resubmit(db, x, user, "images_changed_resubmitted")
    db.commit()
    return ImageOut(id=img.id, url=img.image_url, position=img.position)


@router.delete("/{listing_id}/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_image(
    listing_id: uuid.UUID,
    image_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    x = _own(db, listing_id, user)
    img = db.get(ListingImage, image_id)
    if img is None or img.listing_id != x.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Image not found")
    db.delete(img)
    db.commit()
