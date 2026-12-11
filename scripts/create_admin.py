"""CLI utility to create or promote an administrator account."""

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.seed import seed_defaults  # noqa: E402
from app.db.session import AsyncSessionLocal  # noqa: E402
from app.models.user import User, UserRole  # noqa: E402


async def create_admin_user(email: str, password: str, full_name: str) -> None:
    """Create a new admin user or update an existing account to admin."""
    async with AsyncSessionLocal() as db:
        await seed_defaults(db)
        norm_email = email.lower().strip()
        existing = (
            await db.execute(select(User).where(User.email == norm_email))
        ).scalar_one_or_none()
        if existing is not None:
            existing.role = UserRole.ADMIN
            existing.is_active = True
            existing.full_name = full_name
            existing.password_hash = hash_password(password)
            action = "Updated existing admin user"
        else:
            db.add(
                User(
                    full_name=full_name,
                    email=norm_email,
                    password_hash=hash_password(password),
                    role=UserRole.ADMIN,
                    is_active=True,
                )
            )
            action = "Created admin user"
        await db.commit()
        print(f"{action}: {norm_email}")


def main() -> None:
    """Parse CLI args and create/update admin user."""
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Create or promote a TrafficEye AI admin user."
    )
    parser.add_argument(
        "--email", default=settings.admin_email, help="Admin email address"
    )
    parser.add_argument(
        "--password", default=settings.admin_password, help="Admin password"
    )
    parser.add_argument(
        "--name", default=settings.admin_full_name, help="Admin full name"
    )
    args = parser.parse_args()
    asyncio.run(create_admin_user(args.email, args.password, args.name))


if __name__ == "__main__":
    main()
