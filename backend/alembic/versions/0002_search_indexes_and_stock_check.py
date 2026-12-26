"""search indexes and stock check

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_listings_quantity_range",
        "listings",
        "quantity_available >= 0 AND quantity_available <= quantity_total",
    )
    op.execute(
        "CREATE INDEX ix_listings_embedding_hnsw ON listings "
        "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )
    op.execute(
        "CREATE INDEX ix_listings_fts ON listings "
        "USING gin (to_tsvector('english', title || ' ' || description))"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_listings_fts")
    op.execute("DROP INDEX IF EXISTS ix_listings_embedding_hnsw")
    op.drop_constraint("ck_listings_quantity_range", "listings", type_="check")
