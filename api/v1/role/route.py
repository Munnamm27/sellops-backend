from typing import List

from fastapi import APIRouter, Depends
from sqlmodel import Session

import modules.role.crud as crud
from api.v1.role.schema import (
    PermissionRead,
    RoleCreate,
    RolePermissionsUpdate,
    RoleRead,
    RoleUpdate,
)
from core.database import get_session
from modules.auth.dependencies import require_permission
from modules.user.models import User

role_router = APIRouter(prefix="/roles", tags=["Roles"])
permission_router = APIRouter(prefix="/permissions", tags=["Roles"])


@permission_router.get("", response_model=List[PermissionRead])
def read_permissions(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("role.view")),
):
    return crud.list_permissions(session)


@role_router.get("", response_model=List[RoleRead])
def read_roles(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("role.view")),
):
    return crud.list_roles(session, current_user.organization_id)


@role_router.get("/{uuid}", response_model=RoleRead)
def read_role(
    uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("role.view")),
):
    return crud.role_details(session, crud.get_role(session, uuid, current_user.organization_id))


@role_router.post("", response_model=RoleRead, status_code=201)
def create_role(
    data: RoleCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("role.create")),
):
    return crud.create_role(session=session, actor=current_user, **data.model_dump())


@role_router.patch("/{uuid}", response_model=RoleRead)
def update_role(
    uuid: str,
    data: RoleUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("role.update")),
):
    return crud.update_role(session=session, actor=current_user, role_uuid=uuid, **data.model_dump())


@role_router.put("/{uuid}/permissions", response_model=RoleRead)
def set_role_permissions(
    uuid: str,
    data: RolePermissionsUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("role.update")),
):
    return crud.set_role_permissions(session, current_user, uuid, data.permissions)


@role_router.delete("/{uuid}")
def delete_role(
    uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("role.delete")),
):
    return crud.delete_role(session, current_user, uuid)
