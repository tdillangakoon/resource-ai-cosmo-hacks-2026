from pgvector.sqlalchemy import Vector  # noqa: F401  (registers the type for autogenerate)
from sqlalchemy import text

from alembic import context
from app.db.models import Base
from app.db.session import engine

target_metadata = Base.metadata


# Expression indexes are rewritten by Postgres, so autogenerate always reports false drift.
# They are managed by hand in migrations (see 0002).
HAND_MANAGED_INDEXES = {"ix_listings_fts"}


def include_object(obj, name, type_, reflected, compare_to):
    return not (type_ == "index" and name in HAND_MANAGED_INDEXES)


def run_migrations_online() -> None:
    with engine.connect() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        connection.commit()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
