"""Photo-to-listing (spec 10.2). The user always reviews and edits; AI never publishes anything."""

from pydantic import BaseModel, field_validator

from app.ai.client import AIUnavailable, GeminiClient
from app.core.constants import CATEGORIES
from app.db.models import Condition, ListingType

PROMPT = f"""You help people list unused household or student items for free reuse.
Look at the photo (and the optional note) and return ONE JSON object with exactly these keys:
- "title": short, specific, max 80 characters (e.g. "Table fan, 3 speeds")
- "category": one of {CATEGORIES}
- "condition": one of {[c.value for c in Condition]} (judge only from what is visible)
- "description": 1-3 plain sentences describing only what is visible or stated in the note.
  Do not invent brand, age, defects or working order that you cannot see.
- "suggested_type": one of {[t.value for t in ListingType]}
- "prohibited": true if the item is food, medicine, a weapon, or hazardous/regulated, else false
- "prohibited_reason": short reason if prohibited, else ""
Return JSON only."""


class ListingDraft(BaseModel):
    title: str
    category: str = "other"
    condition: str = Condition.good.value
    description: str = ""
    suggested_type: str = ListingType.donate.value
    prohibited: bool = False
    prohibited_reason: str = ""

    @field_validator("title", mode="before")
    @classmethod
    def _title(cls, v):
        return str(v).strip()[:80] or "Untitled item"

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v):
        v = str(v).strip().lower()
        return v if v in CATEGORIES else "other"

    @field_validator("condition", mode="before")
    @classmethod
    def _condition(cls, v):
        v = str(v).strip().lower()
        return v if v in {c.value for c in Condition} else Condition.good.value

    @field_validator("suggested_type", mode="before")
    @classmethod
    def _type(cls, v):
        v = str(v).strip().lower()
        return v if v in {t.value for t in ListingType} else ListingType.donate.value

    @field_validator("description", "prohibited_reason", mode="before")
    @classmethod
    def _text(cls, v):
        return str(v or "").strip()[:1000]

    @field_validator("prohibited", mode="before")
    @classmethod
    def _bool(cls, v):
        return v is True or str(v).strip().lower() == "true"


class PhotoListingResult(BaseModel):
    ai_used: bool
    draft: ListingDraft | None  # None => show the blank manual form
    message: str = ""


def listing_from_photo(client: GeminiClient, image: bytes, mime: str, note: str = "") -> PhotoListingResult:
    prompt = PROMPT + (f"\nUser note: {note.strip()[:300]}" if note.strip() else "")
    try:
        raw = client.generate_json(prompt, image=image, mime=mime)
        return PhotoListingResult(ai_used=True, draft=ListingDraft.model_validate(raw))
    except (AIUnavailable, ValueError) as e:
        cause = e.__cause__
        response = getattr(cause, "response", None)
        print("photo-to-listing failed:", e, response.text[:500] if response is not None else repr(cause))
        return PhotoListingResult(
            ai_used=False,
            draft=None,
            message="AI suggestions are unavailable right now. Please fill in the form manually.",
        )
