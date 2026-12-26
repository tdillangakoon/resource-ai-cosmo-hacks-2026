import uuid
from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.db.models import Notification


def notify(db: Session, user_id: uuid.UUID, type_: str, payload: dict | None = None) -> None:
    db.add(Notification(user_id=user_id, type=type_, payload=payload or {}))


def notify_many(db: Session, user_ids: Iterable[uuid.UUID], type_: str, payload: dict | None = None) -> None:
    for uid in set(user_ids):
        notify(db, uid, type_, payload)
