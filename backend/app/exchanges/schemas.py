import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ExchangeCreate(BaseModel):
    listing_id: uuid.UUID
    quantity: int = Field(default=1, ge=1, le=1000)
    message: str | None = Field(default=None, max_length=500)
    decision_id: uuid.UUID | None = (
        None  # from /search when adaptive ranking is on; lets outcomes feed learning
    )


class FeedbackIn(BaseModel):
    usefulness: int = Field(ge=1, le=5)
    would_have_bought: bool | None = None  # self-reported; drives the "purchases avoided" metric
    comment: str | None = Field(default=None, max_length=500)


class Person(BaseModel):
    id: uuid.UUID
    name: str


class Contact(BaseModel):
    """The other party's contact details. Only present once the owner has accepted."""

    name: str
    phone: str | None
    email: str


class ListingRef(BaseModel):
    id: uuid.UUID
    title: str
    image_url: str | None
    area_name: str | None


class ExchangeOut(BaseModel):
    id: uuid.UUID
    status: str
    quantity: int
    message: str | None
    created_at: datetime
    completed_at: datetime | None
    my_role: Literal["requester", "owner"]
    listing: ListingRef
    requester: Person
    owner: Person
    owner_confirmed: bool
    requester_confirmed: bool
    contact: Contact | None
    feedback_given: bool
