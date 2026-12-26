import uuid

from sqlalchemy.orm import Session

from app.db.models import AuditLog


def log_audit(
    db: Session,
    actor_id: uuid.UUID | None,
    entity_type: str,
    entity_id: uuid.UUID,
    action: str,
    from_status: str | None = None,
    to_status: str | None = None,
) -> None:
    """Who did what, when (created_at). Added to the caller's transaction, so it commits or rolls back with it."""
    db.add(
        AuditLog(
            actor_id=actor_id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            from_status=from_status,
            to_status=to_status,
        )
    )
