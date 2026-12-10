from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session

from core.pagination import paginate
from core.soft_delete import select_active, soft_delete
from modules.organization.models import Organization
from modules.role import crud as role_crud
from modules.user import crud as user_crud


def list_organizations(session: Session, page: int, limit: int) -> dict:
    return paginate(session, select_active(Organization).order_by(Organization.id), page, limit)


def get_organization(session: Session, organization_uuid: str) -> Organization:
    organization = session.exec(
        select_active(Organization).where(Organization.uuid == organization_uuid)
    ).first()
    if not organization:
        raise HTTPException(status_code=404, detail="Organization not found")
    return organization


def create_organization(session: Session, created_by: int, owner: dict, **fields) -> Organization:
    """Creates the organization, its default roles and its first Owner, all or nothing."""
    organization = Organization(**fields)
    session.add(organization)
    session.flush()

    owner_role = role_crud.create_default_roles(session, organization.id)
    user_crud.add_user(
        session,
        organization_id=organization.id,
        role_id=owner_role.id,
        created_by=created_by,
        **owner,
    )
    session.commit()
    session.refresh(organization)
    return organization


def update_organization(
    session: Session,
    organization: Organization,
    name: Optional[str] = None,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    address: Optional[str] = None,
    logo_url: Optional[str] = None,
    is_active: Optional[bool] = None,
) -> Organization:
    if name is not None:
        organization.name = name
    if email is not None:
        organization.email = email
    if phone is not None:
        organization.phone = phone
    if address is not None:
        organization.address = address
    if logo_url is not None:
        organization.logo_url = logo_url
    if is_active is not None:
        organization.is_active = is_active

    session.add(organization)
    session.commit()
    session.refresh(organization)
    return organization


def delete_organization(session: Session, organization_uuid: str) -> dict:
    soft_delete(session, get_organization(session, organization_uuid))
    session.commit()
    return {"message": "Organization deleted"}
