from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

import modules.organization.crud as crud
from api.v1.organization.schema import (
    OrganizationCreate,
    OrganizationPage,
    OrganizationRead,
    OrganizationSelfUpdate,
    OrganizationUpdate,
)
from core.database import get_session
from modules.auth.dependencies import require_permission, require_superadmin
from modules.user.models import User

organization_router = APIRouter(prefix="/organizations", tags=["Organizations"])


# ── Own organization ─────────────────────────────────────────────────────────
# declared before /{uuid} so "me" is not read as a uuid


@organization_router.get("/me", response_model=OrganizationRead)
def read_my_organization(current_user: User = Depends(require_permission("organization.view"))):
    return current_user.organization


@organization_router.patch("/me", response_model=OrganizationRead)
def update_my_organization(
    data: OrganizationSelfUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("organization.update")),
):
    organization = crud.get_organization(session, current_user.organization.uuid)
    return crud.update_organization(session, organization, **data.model_dump())


# ── Platform superadmin ──────────────────────────────────────────────────────


@organization_router.get("", response_model=OrganizationPage)
def read_organizations(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_superadmin),
):
    return crud.list_organizations(session, page, limit)


@organization_router.post("", response_model=OrganizationRead, status_code=201)
def create_organization(
    data: OrganizationCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_superadmin),
):
    return crud.create_organization(
        session=session,
        created_by=current_user.id,
        owner=data.owner.model_dump(),
        **data.model_dump(exclude={"owner"}),
    )


@organization_router.get("/{uuid}", response_model=OrganizationRead)
def read_organization(
    uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_superadmin),
):
    return crud.get_organization(session, uuid)


@organization_router.patch("/{uuid}", response_model=OrganizationRead)
def update_organization(
    uuid: str,
    data: OrganizationUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_superadmin),
):
    organization = crud.get_organization(session, uuid)
    return crud.update_organization(session, organization, **data.model_dump())


@organization_router.delete("/{uuid}")
def delete_organization(
    uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_superadmin),
):
    return crud.delete_organization(session, uuid)
