"""All tables from spec section 8. P2 learning tables are included but unused until the bandit."""

import enum
import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.core.config import get_settings

EMBEDDING_DIM = get_settings().embedding_dim
# pgvector on Postgres; plain JSON on SQLite so unit tests run without a database server
EmbeddingType = Vector(EMBEDDING_DIM).with_variant(JSON, "sqlite")


def _enum(e: type[enum.Enum]) -> Enum:
    return Enum(e, native_enum=False, length=20, values_callable=lambda x: [m.value for m in x])


class UserRole(str, enum.Enum):
    user = "user"
    platform_admin = "platform_admin"


class CommunityType(str, enum.Enum):
    area = "area"
    university = "university"
    open = "open"


class MemberRole(str, enum.Enum):
    member = "member"
    admin = "admin"


class MemberStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class Condition(str, enum.Enum):
    new = "new"
    good = "good"
    fair = "fair"
    worn = "worn"


class ListingType(str, enum.Enum):
    donate = "donate"
    swap = "swap"
    borrow = "borrow"
    sell = "sell"


class ListingStatus(str, enum.Enum):
    draft = "draft"
    pending = "pending"
    approved = "approved"
    reserved = "reserved"
    completed = "completed"
    rejected = "rejected"
    deactivated = "deactivated"
    expired = "expired"


class ExchangeStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    rejected = "rejected"
    completed = "completed"
    cancelled = "cancelled"


class Base(DeclarativeBase):
    pass


class IdMixin:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(IdMixin, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(30))
    preferred_language: Mapped[str] = mapped_column(String(5), default="en")
    role: Mapped[UserRole] = mapped_column(_enum(UserRole), default=UserRole.user)


class Community(IdMixin, Base):
    __tablename__ = "communities"
    name: Mapped[str] = mapped_column(String(160), unique=True)
    type: Mapped[CommunityType] = mapped_column(_enum(CommunityType))
    country: Mapped[str] = mapped_column(String(80), default="Sri Lanka")
    region: Mapped[str | None] = mapped_column(String(120))
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    description: Mapped[str | None] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    join_code: Mapped[str | None] = mapped_column(String(32))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class Membership(IdMixin, Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "community_id"),)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    community_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("communities.id"), index=True)
    role: Mapped[MemberRole] = mapped_column(_enum(MemberRole), default=MemberRole.member)
    status: Mapped[MemberStatus] = mapped_column(_enum(MemberStatus), default=MemberStatus.pending)


class Listing(IdMixin, Base):
    __tablename__ = "listings"
    __table_args__ = (
        # Backstop for atomic reservations: stock can never go negative or exceed the total
        CheckConstraint(
            "quantity_available >= 0 AND quantity_available <= quantity_total",
            name="ck_listings_quantity_range",
        ),
        # Postgres-only search indexes (skipped on SQLite so unit tests still run)
        Index(
            "ix_listings_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ).ddl_if(dialect="postgresql"),
        Index(
            "ix_listings_fts",
            text("to_tsvector('english', title || ' ' || description)"),
            postgresql_using="gin",
        ).ddl_if(dialect="postgresql"),
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    community_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("communities.id"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(60), index=True)
    condition: Mapped[Condition] = mapped_column(_enum(Condition), default=Condition.good)
    quantity_total: Mapped[int] = mapped_column(Integer, default=1)
    quantity_available: Mapped[int] = mapped_column(Integer, default=1)
    listing_type: Mapped[ListingType] = mapped_column(_enum(ListingType))
    price_label: Mapped[str | None] = mapped_column(String(60))  # sell = label only, no payments
    unit_price_lkr: Mapped[int | None] = mapped_column(Integer)  # price of ONE item
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    area_name: Mapped[str | None] = mapped_column(String(120))  # public; exact address never stored
    status: Mapped[ListingStatus] = mapped_column(
        _enum(ListingStatus), default=ListingStatus.pending, index=True
    )
    embedding = mapped_column(EmbeddingType, nullable=True)  # filled by background task on approval
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)  # admin's reason when rejecting

    images: Mapped[list["ListingImage"]] = relationship(
        back_populates="listing", order_by="ListingImage.position", cascade="all, delete-orphan"
    )


class ListingImage(IdMixin, Base):
    __tablename__ = "listing_images"
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id"), index=True)
    image_url: Mapped[str] = mapped_column(String(500))
    position: Mapped[int] = mapped_column(Integer, default=0)
    listing: Mapped[Listing] = relationship(back_populates="images")


class ExchangeRequest(IdMixin, Base):
    __tablename__ = "exchange_requests"
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id"), index=True)
    requester_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ExchangeStatus] = mapped_column(_enum(ExchangeStatus), default=ExchangeStatus.pending)
    decision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("bandit_decisions.id", name="fk_exchange_requests_decision_id")
    )  # P2 learning
    owner_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)  # both confirm completion
    requester_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WantedPost(IdMixin, Base):
    __tablename__ = "wanted_posts"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    community_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("communities.id"))
    text: Mapped[str] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(60))
    lat: Mapped[float | None] = mapped_column(Float)  # lets matching respect "in range"
    lng: Mapped[float | None] = mapped_column(Float)
    embedding = mapped_column(EmbeddingType, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="open")


class Notification(IdMixin, Base):
    __tablename__ = "notifications"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    type: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    read: Mapped[bool] = mapped_column(Boolean, default=False)


class Report(IdMixin, Base):
    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("listing_id", "reporter_id", name="uq_reports_listing_reporter"),)
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id"), index=True)
    reporter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open")


class Feedback(IdMixin, Base):
    __tablename__ = "feedback"
    __table_args__ = (UniqueConstraint("exchange_id", "user_id", name="uq_feedback_exchange_user"),)
    exchange_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exchange_requests.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    usefulness: Mapped[int] = mapped_column(Integer)  # 1-5
    would_have_bought: Mapped[bool | None] = mapped_column(Boolean)  # self-reported
    comment: Mapped[str | None] = mapped_column(Text)


class Interaction(IdMixin, Base):
    __tablename__ = "interactions"
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    event_type: Mapped[str] = mapped_column(String(20))  # viewed / clicked / requested
    event_data: Mapped[dict] = mapped_column(JSON, default=dict)


class AuditLog(IdMixin, Base):
    """Who changed what, when: approvals and exchange status changes (spec: auditability)."""

    __tablename__ = "audit_log"
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    action: Mapped[str] = mapped_column(String(40))
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str | None] = mapped_column(String(20))


# ---- P2 (adaptive ranking). Created now so the schema is stable; unused until the bandit. ----
class ModelVersion(IdMixin, Base):
    __tablename__ = "model_versions"
    name: Mapped[str] = mapped_column(String(80))
    version: Mapped[str] = mapped_column(String(40))
    artifact_ref: Mapped[str | None] = mapped_column(String(300))


class BanditDecision(IdMixin, Base):
    __tablename__ = "bandit_decisions"
    request_context: Mapped[dict] = mapped_column(JSON, default=dict)
    strategy_chosen: Mapped[str] = mapped_column(String(40))
    propensity: Mapped[float] = mapped_column(Float)
    model_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("model_versions.id"))


class RewardEvent(IdMixin, Base):
    __tablename__ = "reward_events"
    decision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bandit_decisions.id"), index=True)
    reward_value: Mapped[float] = mapped_column(Float)
    outcome_type: Mapped[str] = mapped_column(String(40))
