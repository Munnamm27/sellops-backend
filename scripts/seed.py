"""Syncs permissions and creates the platform superadmin from .env. Safe to run again."""

from sqlmodel import Session

import modules.models  # noqa: F401
from core.config import settings
from core.database import engine
from core.security import hash_password
from core.soft_delete import select_active
from modules.role.crud import sync_permissions
from modules.user.models import User


def seed(session: Session) -> None:
    sync_permissions(session)

    if session.exec(select_active(User).where(User.is_superadmin)).first():
        print("Superadmin already exists")
        return
    if not settings.superadmin_email or len(settings.superadmin_password or "") < 8:
        raise SystemExit("Set SUPERADMIN_EMAIL and SUPERADMIN_PASSWORD (8+ characters) in .env")

    session.add(
        User(
            name="Superadmin",
            email=settings.superadmin_email.strip().lower(),
            hashed_password=hash_password(settings.superadmin_password),
            is_superadmin=True,
        )
    )
    session.commit()
    print("Superadmin created")


if __name__ == "__main__":
    with Session(engine) as session:
        seed(session)
