import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.models import Community
from app.db.session import get_db
from app.impact.service import summary

router = APIRouter(prefix="/impact", tags=["impact"])


@router.get("/summary")
def impact_summary(community_id: uuid.UUID | None = None, db: Session = Depends(get_db)):
    """Public dashboard numbers. Omit community_id for platform-wide totals."""
    if community_id and db.get(Community, community_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Community not found")
    return summary(db, community_id)
