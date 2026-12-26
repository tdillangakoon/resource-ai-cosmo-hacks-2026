import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.schemas import LoginIn, RefreshIn, RegisterIn, TokenOut, UserOut
from app.core.deps import get_current_user
from app.core.ratelimit import rate_limit
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.db.models import Community, CommunityType, Membership, MemberStatus, User
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


def _tokens(user: User) -> TokenOut:
    uid = str(user.id)
    return TokenOut(access_token=create_token(uid, "access"), refresh_token=create_token(uid, "refresh"))


@router.post(
    "/register",
    response_model=TokenOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("register", 40, 3600))],
)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user = User(
        email=email,
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        phone=body.phone,
        preferred_language=body.preferred_language,
    )
    db.add(user)
    db.flush()
    # Everyone starts in the default open community so they can list and request items straight away
    open_community = db.scalar(select(Community).where(Community.type == CommunityType.open))
    if open_community:
        db.add(Membership(user_id=user.id, community_id=open_community.id, status=MemberStatus.approved))
    db.commit()
    return _tokens(user)


@router.post("/login", response_model=TokenOut, dependencies=[Depends(rate_limit("login", 30, 60))])
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    # same error for unknown email and wrong password: no account enumeration
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return _tokens(user)


@router.post("/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, db: Session = Depends(get_db)):
    user_id = decode_token(body.refresh_token, "refresh")
    user = db.get(User, uuid.UUID(user_id)) if user_id else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    return _tokens(user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
