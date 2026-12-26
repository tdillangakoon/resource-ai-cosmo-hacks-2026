"""Real concurrency on Postgres: many owners' accept calls race for limited stock. Needs TEST_DATABASE_URL."""

import threading
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import sessionmaker

from app.db.models import (
    Community,
    CommunityType,
    ExchangeRequest,
    Listing,
    ListingStatus,
    ListingType,
    User,
)
from app.exchanges import service


def _world(db, stock: int, requesters: int):
    owner = User(email=f"o{uuid.uuid4().hex[:6]}@x.com", password_hash="h", full_name="Owner")
    comm = Community(name=f"C{uuid.uuid4().hex[:6]}", type=CommunityType.area)
    db.add_all([owner, comm])
    db.flush()
    item = Listing(
        owner_id=owner.id,
        community_id=comm.id,
        title="Scarce item",
        category="other",
        listing_type=ListingType.donate,
        quantity_total=stock,
        quantity_available=stock,
        status=ListingStatus.approved,
    )
    db.add(item)
    db.flush()
    ids = []
    for i in range(requesters):
        u = User(email=f"r{i}{uuid.uuid4().hex[:6]}@x.com", password_hash="h", full_name=f"Requester {i}")
        db.add(u)
        db.flush()
        ex = ExchangeRequest(listing_id=item.id, requester_id=u.id, quantity=1)
        db.add(ex)
        db.flush()
        ids.append(ex.id)
    db.commit()
    return owner.id, item.id, ids


@pytest.mark.parametrize("stock,requesters", [(1, 2), (3, 8), (5, 12)])
def test_concurrent_accepts_never_oversell(pg_db, stock, requesters):
    engine = pg_db.get_bind()
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    owner_id, listing_id, exchange_ids = _world(pg_db, stock, requesters)

    barrier = threading.Barrier(requesters)
    results: list[str] = []
    lock = threading.Lock()

    def worker(exchange_id):
        with Session() as s:
            owner = s.get(User, owner_id)
            barrier.wait()  # all accepts start at the same instant
            try:
                service.accept(s, exchange_id, owner)
                outcome = "ok"
            except HTTPException as e:
                outcome = f"http{e.status_code}"
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker, args=(i,)) for i in exchange_ids]
    [t.start() for t in threads]
    [t.join(timeout=30) for t in threads]

    assert results.count("ok") == stock, results  # exactly the stock, never more
    assert results.count("http409") == requesters - stock, results
    pg_db.expire_all()
    item = pg_db.get(Listing, listing_id)
    assert item.quantity_available == 0 and item.status == ListingStatus.reserved


def test_database_check_blocks_negative_stock(pg_db):
    from sqlalchemy.exc import IntegrityError

    _, listing_id, _ = _world(pg_db, 1, 0)
    item = pg_db.get(Listing, listing_id)
    item.quantity_available = -1
    with pytest.raises(IntegrityError):
        pg_db.commit()
    pg_db.rollback()
