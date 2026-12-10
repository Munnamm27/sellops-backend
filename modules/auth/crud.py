from datetime import timedelta
from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session

from core.base_model import utcnow
from core.config import settings
from core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from core.soft_delete import select_active, soft_delete
from modules.auth.models import RefreshToken
from modules.role import crud as role_crud
from modules.user.models import User


def can_sign_in(user: Optional[User]) -> bool:
    """The user is active, and so is their organization."""
    if not user or user.deleted_at or not user.is_active:
        return False
    if user.is_superadmin:
        return True
    organization = user.organization
    return bool(organization and not organization.deleted_at and organization.is_active)


def login(
    session: Session,
    identifier: str,
    password: str,
    user_agent: Optional[str] = None,
    ip: Optional[str] = None,
) -> dict:
    identifier = identifier.strip()
    column = User.email if "@" in identifier else User.phone
    value = identifier.lower() if "@" in identifier else identifier
    user = session.exec(select_active(User).where(column == value)).first()

    if (
        not user
        or user.is_bot
        or not verify_password(password, user.hashed_password)
        or not can_sign_in(user)
    ):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    user.last_login_at = utcnow()
    session.add(user)
    tokens = _issue_tokens(session, user, user_agent, ip)
    session.commit()
    return tokens


def refresh(
    session: Session,
    refresh_token: str,
    user_agent: Optional[str] = None,
    ip: Optional[str] = None,
) -> dict:
    """Each refresh token works once: it is replaced by a new one."""
    row = _find_token(session, refresh_token)
    user = session.get(User, row.user_id) if row else None

    if not row or row.expires_at <= utcnow() or not can_sign_in(user):
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    soft_delete(session, row)
    tokens = _issue_tokens(session, user, user_agent, ip)
    session.commit()
    return tokens


def logout(session: Session, refresh_token: str) -> dict:
    row = _find_token(session, refresh_token)
    if row:
        soft_delete(session, row)
        session.commit()
    return {"message": "Logged out"}


def revoke_all_tokens(session: Session, user_id: int) -> None:
    """Does not commit."""
    for row in session.exec(select_active(RefreshToken).where(RefreshToken.user_id == user_id)).all():
        soft_delete(session, row)


def change_password(session: Session, user: User, old_password: str, new_password: str) -> dict:
    if not verify_password(old_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Old password is incorrect")
    if old_password == new_password:
        raise HTTPException(status_code=400, detail="New password must be different")

    user.hashed_password = hash_password(new_password)
    session.add(user)
    revoke_all_tokens(session, user.id)
    session.commit()
    return {"message": "Password changed. Please log in again on other devices."}


def get_me(session: Session, user: User) -> dict:
    """Everything the frontend needs to decide what to show."""
    return {
        **user.model_dump(),
        "organization": user.organization,
        "role": user.role,
        # the superadmin has no organization, so no organization screens
        "permissions": [] if user.is_superadmin else sorted(role_crud.get_user_permissions(session, user)),
    }


def _find_token(session: Session, refresh_token: str) -> Optional[RefreshToken]:
    # row lock, so the same token cannot be used twice at the same moment
    return session.exec(
        select_active(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(refresh_token))
        .with_for_update()
    ).first()


def _issue_tokens(session: Session, user: User, user_agent: Optional[str], ip: Optional[str]) -> dict:
    refresh_token = new_refresh_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
            user_agent=user_agent,
            ip=ip,
        )
    )
    return {
        "access_token": create_access_token(user.uuid),
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }
