from typing import List, Optional, Set

from fastapi import HTTPException
from sqlmodel import Session

from core.soft_delete import select_active, soft_delete
from modules.role.catalogue import ALL_PERMISSIONS
from modules.role.default_roles import BOT_PERMISSIONS, DEFAULT_ROLES, OWNER
from modules.role.models import Permission, Role, RolePermission
from modules.user.models import User


def sync_permissions(session: Session) -> None:
    """Makes the permissions table match the code, and keeps Owner roles holding everything."""
    existing = {p.code: p for p in session.exec(select_active(Permission)).all()}

    for code, description in ALL_PERMISSIONS.items():
        permission = existing.get(code) or Permission(code=code, module="", description="")
        permission.module = code.split(".")[0]
        permission.description = description
        session.add(permission)

    for code, permission in existing.items():
        if code not in ALL_PERMISSIONS:
            soft_delete(session, permission)
    session.flush()

    for role in session.exec(select_active(Role).where(Role.is_system)).all():
        _set_permissions(session, role, set(ALL_PERMISSIONS))
    # bot roles keep what the agent needs, also when that list grows
    bot_roles = session.exec(
        select_active(Role)
        .join(User, User.role_id == Role.id)
        .where(User.is_bot, User.deleted_at.is_(None))
    ).all()
    for role in {r.id: r for r in bot_roles}.values():
        _set_permissions(session, role, get_role_permission_codes(session, role.id) | BOT_PERMISSIONS)
    session.commit()


def get_role_permission_codes(session: Session, role_id: int) -> Set[str]:
    statement = (
        select_active(Permission)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role_id, RolePermission.deleted_at.is_(None))
    )
    return {p.code for p in session.exec(statement).all()}


def get_user_permissions(session: Session, user: User) -> Set[str]:
    if user.is_superadmin:
        return set(ALL_PERMISSIONS)
    if not user.role or user.role.deleted_at:
        return set()
    return get_role_permission_codes(session, user.role_id)


def ensure_can_grant(session: Session, actor: User, codes: Set[str]) -> None:
    """Nobody can hand out, or take control of, more access than they have."""
    if not codes <= get_user_permissions(session, actor):
        raise HTTPException(status_code=403, detail="This needs permissions you do not have")


def list_permissions(session: Session):
    return session.exec(select_active(Permission).order_by(Permission.code)).all()


def get_role(session: Session, role_uuid: str, organization_id: int) -> Role:
    role = session.exec(
        select_active(Role).where(Role.uuid == role_uuid, Role.organization_id == organization_id)
    ).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")
    return role


def role_details(session: Session, role: Role) -> dict:
    return {
        **role.model_dump(),
        "permissions": sorted(get_role_permission_codes(session, role.id)),
    }


def list_roles(session: Session, organization_id: int):
    roles = session.exec(
        select_active(Role).where(Role.organization_id == organization_id).order_by(Role.id)
    ).all()
    return [role_details(session, role) for role in roles]


def create_default_roles(session: Session, organization_id: int) -> Role:
    """Does not commit. Returns the Owner role."""
    owner = None
    for name, codes in DEFAULT_ROLES.items():
        role = Role(organization_id=organization_id, name=name, is_system=name == OWNER)
        session.add(role)
        session.flush()
        _set_permissions(session, role, set(codes))
        if name == OWNER:
            owner = role
    return owner


def create_role(
    session: Session,
    actor: User,
    name: str,
    description: Optional[str],
    permissions: List[str],
) -> dict:
    ensure_can_grant(session, actor, _validate_codes(permissions))
    _ensure_name_free(session, actor.organization_id, name)

    role = Role(organization_id=actor.organization_id, name=name, description=description)
    session.add(role)
    session.flush()
    _set_permissions(session, role, set(permissions))
    session.commit()
    session.refresh(role)
    return role_details(session, role)


def update_role(
    session: Session,
    actor: User,
    role_uuid: str,
    name: Optional[str] = None,
    description: Optional[str] = None,
) -> dict:
    role = _get_editable_role(session, actor, role_uuid)

    if name is not None and name != role.name:
        _ensure_name_free(session, actor.organization_id, name)
        role.name = name
    if description is not None:
        role.description = description

    session.add(role)
    session.commit()
    session.refresh(role)
    return role_details(session, role)


def set_role_permissions(session: Session, actor: User, role_uuid: str, permissions: List[str]) -> dict:
    role = _get_editable_role(session, actor, role_uuid)
    ensure_can_grant(session, actor, _validate_codes(permissions))

    _set_permissions(session, role, set(permissions))
    session.commit()
    session.refresh(role)
    return role_details(session, role)


def delete_role(session: Session, actor: User, role_uuid: str) -> dict:
    role = _get_editable_role(session, actor, role_uuid)
    if session.exec(select_active(User).where(User.role_id == role.id)).first():
        raise HTTPException(status_code=400, detail="Role is still assigned to users")

    _set_permissions(session, role, set())
    soft_delete(session, role)
    session.commit()
    return {"message": "Role deleted"}


def _get_editable_role(session: Session, actor: User, role_uuid: str) -> Role:
    role = get_role(session, role_uuid, actor.organization_id)
    if role.is_system:
        raise HTTPException(status_code=400, detail="The Owner role cannot be changed")
    ensure_can_grant(session, actor, get_role_permission_codes(session, role.id))
    return role


def _validate_codes(codes: List[str]) -> Set[str]:
    unknown = set(codes) - set(ALL_PERMISSIONS)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown permissions: {sorted(unknown)}")
    return set(codes)


def _ensure_name_free(session: Session, organization_id: int, name: str) -> None:
    statement = select_active(Role).where(Role.organization_id == organization_id, Role.name == name)
    if session.exec(statement).first():
        raise HTTPException(status_code=409, detail="A role with this name already exists")


def _set_permissions(session: Session, role: Role, codes: Set[str]) -> None:
    """Does not commit."""
    rows = session.exec(select_active(RolePermission).where(RolePermission.role_id == role.id)).all()
    wanted = {
        p.id for p in session.exec(select_active(Permission).where(Permission.code.in_(codes))).all()
    }

    for row in rows:
        if row.permission_id not in wanted:
            soft_delete(session, row)
    for permission_id in wanted - {row.permission_id for row in rows}:
        session.add(RolePermission(role_id=role.id, permission_id=permission_id))
    session.flush()
