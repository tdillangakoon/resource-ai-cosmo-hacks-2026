from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.schemas import UserOut
from app.core.deps import get_current_user
from app.db.models import User
from app.db.session import get_db

router = APIRouter(prefix="/users", tags=["users"])


class ProfileOut(UserOut):
    phone: str | None


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=30)  # revealed only after an owner accepts a request
    preferred_language: str | None = Field(default=None, pattern="^(en|si|ta)$")


@router.get("/me", response_model=ProfileOut)
def get_profile(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=ProfileOut)
def update_profile(
    body: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    db.commit()
    return user
