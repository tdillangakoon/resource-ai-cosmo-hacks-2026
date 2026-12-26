import uuid
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.client import GeminiClient, get_ai_client
from app.core.constants import CATEGORIES
from app.core.deps import get_current_user
from app.core.permissions import is_approved_member
from app.core.ratelimit import rate_limit_user
from app.db.models import User, WantedPost
from app.db.session import get_db
from app.wanted.service import embed_wanted_task

router = APIRouter(prefix="/wanted", tags=["wanted"])


class WantedCreate(BaseModel):
    text: str = Field(min_length=3, max_length=500)
    category: str | None = None
    community_id: uuid.UUID | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("category")
    @classmethod
    def _cat(cls, v):
        if v is None:
            return v
        v = v.strip().lower()
        if v not in CATEGORIES:
            raise ValueError(f"category must be one of {CATEGORIES}")
        return v

    @model_validator(mode="after")
    def _loc(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Give both lat and lng, or neither")
        self.text = self.text.strip()
        return self


class WantedOut(BaseModel):
    id: uuid.UUID
    text: str
    category: str | None
    community_id: uuid.UUID | None
    posted_by: str  # first name only
    is_mine: bool
    status: str
    created_at: datetime


def _out(p: WantedPost, owner: User, me: User) -> WantedOut:
    return WantedOut(
        id=p.id,
        text=p.text,
        category=p.category,
        community_id=p.community_id,
        posted_by=owner.full_name.split()[0],
        is_mine=p.user_id == me.id,
        status=p.status,
        created_at=p.created_at,
    )


@router.post(
    "",
    response_model=WantedOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_user("wanted-create", 10, 3600))],
)
def create_wanted(
    body: WantedCreate,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: GeminiClient = Depends(get_ai_client),
):
    if body.community_id and not is_approved_member(db, user.id, body.community_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not a member of that community")
    post = WantedPost(
        user_id=user.id,
        community_id=body.community_id,
        text=body.text,
        category=body.category,
        lat=body.lat,
        lng=body.lng,
    )
    db.add(post)
    db.commit()
    sessions = sessionmaker(bind=db.get_bind(), autoflush=False, expire_on_commit=False)
    background.add_task(embed_wanted_task, sessions, post.id, client)  # so future listings can match it
    return _out(post, user, user)


@router.get("", response_model=list[WantedOut])
def list_wanted(
    community_id: uuid.UUID | None = None,
    mine: bool = False,
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(WantedPost, User).join(User, User.id == WantedPost.user_id).where(WantedPost.status == "open")
    )
    if community_id:
        stmt = stmt.where(WantedPost.community_id == community_id)
    if mine:
        stmt = stmt.where(WantedPost.user_id == user.id)
    rows = db.execute(stmt.order_by(WantedPost.created_at.desc()).limit(limit).offset(offset)).all()
    return [_out(p, owner, user) for p, owner in rows]


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def close_wanted(post_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.get(WantedPost, post_id)
    if p is None or p.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")
    p.status = "closed"
    db.commit()
