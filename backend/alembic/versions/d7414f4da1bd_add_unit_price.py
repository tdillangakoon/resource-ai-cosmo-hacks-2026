"""add unit price

Revision ID: d7414f4da1bd
Revises: 0003
Create Date: 2026-12-28 09:59:17.040507
"""
from alembic import op
import sqlalchemy as sa
import pgvector.sqlalchemy


revision = 'd7414f4da1bd'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("listings", sa.Column("unit_price_lkr", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("listings", "unit_price_lkr")