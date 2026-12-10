from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

import modules.conversation.crud as crud
from api.v1.conversation.schema import ConversationList, ConversationRead, MessageList, TurnCreate
from core.database import get_session
from modules.auth.dependencies import require_permission
from modules.user.models import User

conversation_router = APIRouter(prefix="/conversations", tags=["Conversations"])


@conversation_router.get("", response_model=ConversationList)
def read_conversations(
    page: int = Query(1, ge=1),
    limit: int = Query(30, ge=1, le=100),
    page_id: Optional[str] = Query(None, max_length=30),
    search: Optional[str] = Query(None, max_length=100),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("conversation.view")),
):
    return crud.list_conversations(session, current_user.organization_id, page, limit, page_id, search)


@conversation_router.get("/{conversation_uuid}/messages", response_model=MessageList)
def read_messages(
    conversation_uuid: str,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("conversation.view")),
):
    return crud.list_messages(session, current_user.organization_id, conversation_uuid, page, limit)


@conversation_router.post("/turns", response_model=ConversationRead, status_code=201)
def record_turn(
    data: TurnCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("conversation.create")),
):
    return crud.record_turn(session, current_user, data.model_dump())
