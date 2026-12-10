from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

import modules.handoff.crud as crud
from api.v1.handoff.schema import HandoffCreate, HandoffList, HandoffRead
from core.database import get_session
from modules.auth.dependencies import require_permission
from modules.user.models import User

handoff_router = APIRouter(prefix="/handoffs", tags=["Handoffs"])


@handoff_router.get("", response_model=HandoffList)
def read_handoffs(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    status: Literal["open", "resolved", "all"] = "open",
    page_id: Optional[str] = Query(None, max_length=30),
    sender_id: Optional[str] = Query(None, max_length=64),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("handoff.view")),
):
    return crud.list_handoffs(
        session, current_user.organization_id, page, limit, status, page_id, sender_id
    )


@handoff_router.post("", response_model=HandoffRead, status_code=201)
def open_handoff(
    data: HandoffCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("handoff.create")),
):
    return crud.open_handoff(session, current_user, **data.model_dump())


@handoff_router.post("/{handoff_uuid}/resolve", response_model=HandoffRead)
def resolve_handoff(
    handoff_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("handoff.resolve")),
):
    return crud.resolve_handoff(session, current_user, handoff_uuid)
