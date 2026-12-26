import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import MemberRole, Membership, MemberStatus, User, UserRole


def get_membership(db: Session, user_id: uuid.UUID, community_id: uuid.UUID) -> Membership | None:
    return db.scalar(
        select(Membership).where(Membership.user_id == user_id, Membership.community_id == community_id)
    )


def is_approved_member(db: Session, user_id: uuid.UUID, community_id: uuid.UUID) -> bool:
    m = get_membership(db, user_id, community_id)
    return m is not None and m.status == MemberStatus.approved


def is_community_admin(db: Session, user: User, community_id: uuid.UUID) -> bool:
    if user.role == UserRole.platform_admin:
        return True
    m = get_membership(db, user.id, community_id)
    return m is not None and m.status == MemberStatus.approved and m.role == MemberRole.admin


def require_community_admin(db: Session, user: User, community_id: uuid.UUID) -> None:
    if not is_community_admin(db, user, community_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Community admin only")


def community_admin_ids(db: Session, community_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        db.scalars(
            select(Membership.user_id).where(
                Membership.community_id == community_id,
                Membership.role == MemberRole.admin,
                Membership.status == MemberStatus.approved,
            )
        )
    )
