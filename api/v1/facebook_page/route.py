from typing import List

from fastapi import APIRouter, Depends
from sqlmodel import Session

import modules.facebook_page.crud as crud
from api.v1.facebook_page.schema import PageCreate, PageRead
from core.database import get_session
from modules.auth.dependencies import require_permission
from modules.user.models import User

facebook_page_router = APIRouter(prefix="/facebook-pages", tags=["Facebook pages"])


@facebook_page_router.get("", response_model=List[PageRead])
def read_pages(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("facebook_page.view")),
):
    return crud.list_pages(session, current_user.organization_id)


@facebook_page_router.post("", response_model=PageRead, status_code=201)
def connect_page(
    data: PageCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("facebook_page.create")),
):
    return crud.connect_page(session, current_user, data.page_id, data.name)


@facebook_page_router.delete("/{page_uuid}")
def disconnect_page(
    page_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("facebook_page.delete")),
):
    return crud.disconnect_page(session, current_user, page_uuid)
