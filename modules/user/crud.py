from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session

from core.pagination import paginate
from core.security import hash_password
from core.soft_delete import select_active, soft_delete
from modules.auth.crud import revoke_all_tokens
from modules.organization.models import Organization
from modules.role import crud as role_crud
from modules.role.models import Role
from modules.user.models import User


def list_users(session: Session, organization_id: int, page: int, limit: int) -> dict:
    statement = select_active(User).where(User.organization_id == organization_id).order_by(User.id)
    return paginate(session, statement, page, limit)


def get_user(session: Session, user_uuid: str, organization_id: int) -> User:
    user = session.exec(
        select_active(User).where(User.uuid == user_uuid, User.organization_id == organization_id)
    ).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def add_user(
    session: Session,
    organization_id: int,
    role_id: int,
    name: str,
    password: str,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    created_by: Optional[int] = None,
) -> User:
    """Does not commit."""
    email = email.lower() if email else None
    _ensure_login_free(session, email, phone)
    user = User(
        organization_id=organization_id,
        role_id=role_id,
        name=name,
        email=email,
        phone=phone,
        hashed_password=hash_password(password),
        created_by=created_by,
    )
    session.add(user)
    session.flush()
    return user


def create_user(
    session: Session,
    actor: User,
    name: str,
    password: str,
    role_uuid: str,
    email: Optional[str] = None,
    phone: Optional[str] = None,
) -> User:
    role = _grantable_role(session, actor, role_uuid)
    user = add_user(
        session,
        organization_id=actor.organization_id,
        role_id=role.id,
        name=name,
        password=password,
        email=email,
        phone=phone,
        created_by=actor.id,
    )
    session.commit()
    session.refresh(user)
    return user


def update_user(
    session: Session,
    actor: User,
    user_uuid: str,
    name: Optional[str] = None,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    password: Optional[str] = None,
    role_uuid: Optional[str] = None,
    is_active: Optional[bool] = None,
) -> User:
    user = _get_manageable_user(session, actor, user_uuid)

    if is_active is False:
        if user.id == actor.id:
            raise HTTPException(status_code=400, detail="You cannot deactivate yourself")
        _ensure_not_last_owner(session, user)

    if role_uuid is not None:
        role = _grantable_role(session, actor, role_uuid)
        if role.id != user.role_id:
            _ensure_not_last_owner(session, user)
            user.role_id = role.id

    email = email.lower() if email else None
    _ensure_login_free(
        session,
        email if email != user.email else None,
        phone if phone != user.phone else None,
    )

    if name is not None:
        user.name = name
    if email is not None:
        user.email = email
    if phone is not None:
        user.phone = phone
    if is_active is not None:
        user.is_active = is_active
    if password is not None:
        user.hashed_password = hash_password(password)

    if password is not None or is_active is False:
        revoke_all_tokens(session, user.id)

    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def delete_user(session: Session, actor: User, user_uuid: str) -> dict:
    user = _get_manageable_user(session, actor, user_uuid)
    if user.id == actor.id:
        raise HTTPException(status_code=400, detail="You cannot delete yourself")
    _ensure_not_last_owner(session, user)

    revoke_all_tokens(session, user.id)
    soft_delete(session, user)
    session.commit()
    return {"message": "User deleted"}


def _get_manageable_user(session: Session, actor: User, user_uuid: str) -> User:
    user = get_user(session, user_uuid, actor.organization_id)
    # otherwise a manager could reset an owner's password and take over the account
    role_crud.ensure_can_grant(session, actor, role_crud.get_user_permissions(session, user))
    return user


def _grantable_role(session: Session, actor: User, role_uuid: str) -> Role:
    role = role_crud.get_role(session, role_uuid, actor.organization_id)
    role_crud.ensure_can_grant(session, actor, role_crud.get_role_permission_codes(session, role.id))
    return role


def _ensure_not_last_owner(session: Session, user: User) -> None:
    if not user.role.is_system or not user.is_active:
        return
    # lock the organization so two owners cannot remove each other at the same moment
    session.exec(
        select_active(Organization).where(Organization.id == user.organization_id).with_for_update()
    ).first()
    other_owner = session.exec(
        select_active(User).where(User.role_id == user.role_id, User.is_active, User.id != user.id)
    ).first()
    if not other_owner:
        raise HTTPException(status_code=400, detail="The organization needs at least one active Owner")


def _ensure_login_free(session: Session, email: Optional[str], phone: Optional[str]) -> None:
    if email and session.exec(select_active(User).where(User.email == email)).first():
        raise HTTPException(status_code=409, detail="Email is already in use")
    if phone and session.exec(select_active(User).where(User.phone == phone)).first():
        raise HTTPException(status_code=409, detail="Phone is already in use")
