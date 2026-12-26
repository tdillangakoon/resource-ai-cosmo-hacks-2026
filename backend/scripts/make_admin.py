"""Promote an existing account to platform admin (the first one has to be made by hand).

python -m scripts.make_admin someone@example.com
"""

import sys

from sqlalchemy import select

from app.db.models import User, UserRole
from app.db.session import SessionLocal


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m scripts.make_admin EMAIL")
    email = sys.argv[1].strip().lower()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            raise SystemExit(f"No account with email {email}. Register it in the app first.")
        user.role = UserRole.platform_admin
        db.commit()
    print(f"{email} is now a platform admin")


if __name__ == "__main__":
    main()
