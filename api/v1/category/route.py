from typing import List

from fastapi import APIRouter, Depends
from sqlmodel import Session

import modules.category.crud as crud
from api.v1.category.schema import (
    CategoryCreate,
    CategoryRead,
    CategoryUpdate,
    SubcategoryCreate,
    SubcategoryRead,
)
from core.database import get_session
from modules.auth.dependencies import require_permission
from modules.user.models import User

category_router = APIRouter(prefix="/categories", tags=["Categories"])
subcategory_router = APIRouter(prefix="/subcategories", tags=["Categories"])


@category_router.get("", response_model=List[CategoryRead])
def read_categories(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("category.view")),
):
    return crud.list_categories(session, current_user.organization_id)


@category_router.get("/{uuid}", response_model=CategoryRead)
def read_category(
    uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("category.view")),
):
    category = crud.get_category(session, uuid, current_user.organization_id)
    return crud.category_details(session, category)


@category_router.post("", response_model=CategoryRead, status_code=201)
def create_category(
    data: CategoryCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("category.create")),
):
    return crud.create_category(session, current_user.organization_id, **data.model_dump())


@category_router.patch("/{uuid}", response_model=CategoryRead)
def update_category(
    uuid: str,
    data: CategoryUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("category.update")),
):
    changes = data.model_dump(exclude_unset=True)
    return crud.update_category(session, current_user.organization_id, uuid, changes)


@category_router.delete("/{uuid}")
def delete_category(
    uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("category.delete")),
):
    return crud.delete_category(session, current_user.organization_id, uuid)


@subcategory_router.get("/{uuid}", response_model=SubcategoryRead)
def read_subcategory(
    uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("category.view")),
):
    subcategory = crud.get_subcategory(session, uuid, current_user.organization_id)
    return crud.subcategory_details(session, subcategory)


@subcategory_router.post("", response_model=SubcategoryRead, status_code=201)
def create_subcategory(
    data: SubcategoryCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("category.create")),
):
    return crud.create_subcategory(session, current_user.organization_id, **data.model_dump())


@subcategory_router.patch("/{uuid}", response_model=SubcategoryRead)
def update_subcategory(
    uuid: str,
    data: CategoryUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("category.update")),
):
    changes = data.model_dump(exclude_unset=True)
    return crud.update_subcategory(session, current_user.organization_id, uuid, changes)


@subcategory_router.delete("/{uuid}")
def delete_subcategory(
    uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("category.delete")),
):
    return crud.delete_subcategory(session, current_user.organization_id, uuid)
