from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

import modules.user.crud as crud
from api.v1.user.schema import UserCreate, UserPage, UserRead, UserUpdate
from core.database import get_session
from modules.auth.dependencies import require_permission
from modules.user.models import User

user_router = APIRouter(prefix="/users", tags=["Users"])


@user_router.get("", response_model=UserPage)
def read_users(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("user.view")),
):
    return crud.list_users(session, current_user.organization_id, page, limit)


@user_router.get("/{uuid}", response_model=UserRead)
def read_user(
    uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("user.view")),
):
    return crud.get_user(session, uuid, current_user.organization_id)


@user_router.post("", response_model=UserRead, status_code=201)
def create_user(
    data: UserCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("user.create")),
):
    return crud.create_user(session=session, actor=current_user, **data.model_dump())


@user_router.patch("/{uuid}", response_model=UserRead)
def update_user(
    uuid: str,
    data: UserUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("user.update")),
):
    return crud.update_user(session=session, actor=current_user, user_uuid=uuid, **data.model_dump())


@user_router.delete("/{uuid}")
def delete_user(
    uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("user.delete")),
):
    return crud.delete_user(session, current_user, uuid)
