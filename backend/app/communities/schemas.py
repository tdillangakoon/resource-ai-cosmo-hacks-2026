import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CommunityCreate(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    type: Literal["area", "university", "open"]
    region: str | None = Field(default=None, max_length=120)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    description: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _both_or_neither(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Give both lat and lng, or neither")
        return self


class CommunityOut(BaseModel):
    id: uuid.UUID
    name: str
    type: str
    country: str
    region: str | None
    description: str | None
    verified: bool
    lat: float | None
    lng: float | None
    member_count: int
    my_status: str | None = None  # pending | approved | rejected, when logged in and related
    my_role: str | None = None
    join_code: str | None = None  # only shown to that community's admins


class JoinIn(BaseModel):
    join_code: str | None = Field(default=None, max_length=32)


class MembershipOut(BaseModel):
    community_id: uuid.UUID
    community_name: str
    status: str
    role: str


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    user_id: uuid.UUID
    full_name: str
    email: str
    status: str
    role: str
    requested_at: datetime


class MemberDecision(BaseModel):
    status: Literal["approved", "rejected"]
    role: Literal["member", "admin"] | None = None


class VerifyIn(BaseModel):
    verified: bool
