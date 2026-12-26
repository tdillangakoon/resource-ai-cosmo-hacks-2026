"""workflow columns, uniqueness rules and the default open community

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("exchange_requests", sa.Column("decision_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_exchange_requests_decision_id", "exchange_requests", "bandit_decisions", ["decision_id"], ["id"]
    )
    op.create_unique_constraint("uq_feedback_exchange_user", "feedback", ["exchange_id", "user_id"])
    op.add_column("listings", sa.Column("review_note", sa.Text(), nullable=True))
    op.create_unique_constraint("uq_reports_listing_reporter", "reports", ["listing_id", "reporter_id"])
    op.add_column("wanted_posts", sa.Column("lat", sa.Float(), nullable=True))
    op.add_column("wanted_posts", sa.Column("lng", sa.Float(), nullable=True))
    # Spec section 4: one default 'open' community for people with no local community
    op.execute(
        "INSERT INTO communities (id, name, type, country, description, verified) "
        "SELECT gen_random_uuid(), 'Open Community', 'open', 'Sri Lanka', "
        "'Default community for anyone without a local community. Anyone can join.', true "
        "WHERE NOT EXISTS (SELECT 1 FROM communities WHERE type = 'open')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM communities WHERE type = 'open' AND name = 'Open Community'")
    op.drop_column("wanted_posts", "lng")
    op.drop_column("wanted_posts", "lat")
    op.drop_constraint("uq_reports_listing_reporter", "reports", type_="unique")
    op.drop_column("listings", "review_note")
    op.drop_constraint("uq_feedback_exchange_user", "feedback", type_="unique")
    op.drop_constraint("fk_exchange_requests_decision_id", "exchange_requests", type_="foreignkey")
    op.drop_column("exchange_requests", "decision_id")
