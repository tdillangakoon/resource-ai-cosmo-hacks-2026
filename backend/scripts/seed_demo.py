"""Load the sample listings from ml/data into the database (idempotent).

  python -m scripts.seed_demo

Everything is clearly labelled sample data: communities are named "[Sample] ...", the owner account uses
@sample.resource.local. Replace with REAL communities and items before submission (spec 10.10).
"""

import json
import os
import secrets
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from app.ai.client import get_ai_client
from app.ai.embeddings import embed_document, listing_text
from app.core.security import hash_password
from app.db.models import (
    Community,
    CommunityType,
    Condition,
    Listing,
    ListingStatus,
    ListingType,
    MemberRole,
    Membership,
    MemberStatus,
    User,
)
from app.db.session import SessionLocal

DATA = Path(__file__).resolve().parents[2] / "ml" / "data" / "sample_listings.json"
COMMUNITIES = {
    "kandy-uni": ("[Sample] Kandy University", CommunityType.university, 7.2906, 80.6337),
    "peradeniya-area": ("[Sample] Peradeniya Area", CommunityType.area, 7.2536, 80.5938),
}


def main() -> None:
    client = get_ai_client()
    password = os.environ.get("SEED_PASSWORD") or secrets.token_urlsafe(12)
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.email == "sample-owner@sample.resource.local"))
        if owner is None:
            owner = User(
                email="sample-owner@sample.resource.local",
                password_hash=hash_password(password),
                full_name="Sample Owner",
            )
            db.add(owner)
            db.flush()
            print(f"Created sample-owner@sample.resource.local, password: {password}")

        communities = {}
        for key, (name, ctype, lat, lng) in COMMUNITIES.items():
            c = db.scalar(select(Community).where(Community.name == name))
            if c is None:
                c = Community(
                    name=name, type=ctype, lat=lat, lng=lng, region="Central Province", created_by=owner.id
                )
                db.add(c)
                db.flush()
                db.add(
                    Membership(
                        user_id=owner.id,
                        community_id=c.id,
                        role=MemberRole.admin,
                        status=MemberStatus.approved,
                    )
                )
            communities[key] = c

        added = embedded = 0
        for item in json.loads(DATA.read_text()):
            community = communities[item["community"]]
            exists = db.scalar(
                select(Listing.id).where(Listing.community_id == community.id, Listing.title == item["title"])
            )
            if exists:
                continue
            vec = embed_document(client, listing_text(item["title"], item["description"], item["category"]))
            db.add(
                Listing(
                    owner_id=owner.id,
                    community_id=community.id,
                    title=item["title"],
                    description=item["description"],
                    category=item["category"],
                    condition=Condition(item["condition"]),
                    quantity_total=item["quantity"],
                    quantity_available=item["quantity"],
                    listing_type=ListingType(item["type"]),
                    lat=item["lat"],
                    lng=item["lng"],
                    area_name=item["area_name"],
                    status=ListingStatus.approved,
                    approved_by=owner.id,
                    approved_at=datetime.now(UTC),
                    embedding=vec,
                )
            )
            added += 1
            embedded += vec is not None
        db.commit()
    print(f"Added {added} listings ({embedded} embedded). Run scripts.backfill_embeddings for the rest.")


if __name__ == "__main__":
    main()
