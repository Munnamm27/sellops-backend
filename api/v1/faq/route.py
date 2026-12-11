from typing import List

from fastapi import APIRouter, Depends
from sqlmodel import Session

import modules.faq.crud as crud
from api.v1.faq.schema import FaqRead, FaqWrite
from core.database import get_session
from modules.auth.dependencies import require_permission
from modules.user.models import User

faq_router = APIRouter(prefix="/faqs", tags=["FAQ"])


@faq_router.get("", response_model=List[FaqRead])
def read_faqs(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("faq.view")),
):
    return crud.list_faqs(session, current_user.organization_id)


@faq_router.post("", response_model=FaqRead, status_code=201)
def add_faq(
    data: FaqWrite,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("faq.create")),
):
    return crud.add_faq(session, current_user, data.question, data.answer)


@faq_router.put("/{faq_uuid}", response_model=FaqRead)
def update_faq(
    faq_uuid: str,
    data: FaqWrite,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("faq.update")),
):
    return crud.update_faq(session, current_user, faq_uuid, data.question, data.answer)


@faq_router.delete("/{faq_uuid}")
def delete_faq(
    faq_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("faq.delete")),
):
    return crud.delete_faq(session, current_user, faq_uuid)
