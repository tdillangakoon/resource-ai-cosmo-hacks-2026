import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.constants import CATEGORIES

ConditionT = Literal["new", "good", "fair", "worn"]
TypeT = Literal["donate", "swap", "borrow", "sell"]


def _check_category(v: str) -> str:
    v = v.strip().lower()
    if v not in CATEGORIES:
        raise ValueError(f"category must be one of {CATEGORIES}")
    return v


class ListingCreate(BaseModel):
    community_id: uuid.UUID
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(default="", max_length=2000)
    category: str
    condition: ConditionT = "good"
    quantity: int = Field(default=1, ge=1, le=1000)
    listing_type: TypeT
    price_label: str | None = Field(default=None, max_length=60)  # label only: no payments in the MVP
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    area_name: str | None = Field(default=None, max_length=120)
    unit_price_lkr: int | None = Field(default=None, ge=1, le=10_000_000)

    _cat = field_validator("category")(_check_category)

    @model_validator(mode="after")
    def _rules(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Give both lat and lng, or neither")
        if self.listing_type != "sell":
            self.price_label = self.unit_price_lkr = None
        elif self.unit_price_lkr:
            self.price_label = f"LKR {self.unit_price_lkr:,} each"
        elif not (self.price_label or "").strip():
            raise ValueError("A price is required for items for sale")
        self.title = self.title.strip()
        return self


class ListingUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    category: str | None = None
    condition: ConditionT | None = None
    quantity: int | None = Field(default=None, ge=1, le=1000)
    listing_type: TypeT | None = None
    price_label: str | None = Field(default=None, max_length=60)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    area_name: str | None = Field(default=None, max_length=120)
    unit_price_lkr: int | None = Field(default=None, ge=1, le=10_000_000)

    @field_validator("category")
    @classmethod
    def _cat(cls, v):
        return None if v is None else _check_category(v)

    @model_validator(mode="after")
    def _price(self):
        if self.unit_price_lkr:
            self.price_label = f"LKR {self.unit_price_lkr:,} each"
        return self


class ApprovalIn(BaseModel):
    status: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=500)


class CommunityBadge(BaseModel):
    id: uuid.UUID
    name: str
    type: str
    verified: bool


class ListingCard(BaseModel):
    id: uuid.UUID
    title: str
    category: str
    condition: str
    listing_type: str
    price_label: str | None
    quantity_available: int
    area_name: str | None
    status: str
    created_at: datetime
    image_url: str | None
    community: CommunityBadge
    unit_price_lkr: int | None = None


class ImageOut(BaseModel):
    id: uuid.UUID
    url: str
    position: int


class OwnerInfo(BaseModel):
    name: str  # first name and initial only
    completed_exchanges: int


class Location(BaseModel):
    lat: float
    lng: float


class ListingDetail(ListingCard):
    description: str
    quantity_total: int
    images: list[ImageOut]
    owner: OwnerInfo
    is_owner: bool
    location: Location | None  # exact point: owner and admins only
    review_note: str | None  # rejection reason: owner and admins only
