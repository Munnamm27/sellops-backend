from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from sqlmodel import Session

import modules.conversation.crud as crud
from api.v1.conversation.schema import ChatPhoto, ChatVoice, ConversationList, ConversationRead, ConversationStats, MessageList, TurnCreate
from core import storage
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


@conversation_router.get("/stats", response_model=ConversationStats)
def read_stats(
    date_from: datetime,
    date_to: datetime,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("conversation.view")),
):
    """date_from is included, date_to is not. Send them with a timezone: a day starts at midnight where the shop is."""
    if date_from.tzinfo is None or date_to.tzinfo is None:
        raise HTTPException(status_code=422, detail="Dates need a timezone, e.g. 2026-12-01T00:00:00+06:00")
    if date_to <= date_from:
        raise HTTPException(status_code=422, detail="date_to must be after date_from")
    return crud.stats(session, current_user.organization_id, date_from, date_to)


@conversation_router.get("/{conversation_uuid}/messages", response_model=MessageList)
def read_messages(
    conversation_uuid: str,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("conversation.view")),
):
    return crud.list_messages(session, current_user.organization_id, conversation_uuid, page, limit)


@conversation_router.delete("/{conversation_uuid}")
def delete_conversation(
    conversation_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("conversation.delete")),
):
    """Hides the chat from SellOps and makes the AI agent start the customer over; nothing is erased."""
    return crud.delete_conversation(session, current_user, conversation_uuid)


@conversation_router.post("/turns", response_model=ConversationRead, status_code=201)
def record_turn(
    data: TurnCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("conversation.create")),
):
    return crud.record_turn(session, current_user, data.model_dump())


@conversation_router.post("/photos", response_model=ChatPhoto, status_code=201)
def upload_photo(file: UploadFile, current_user: User = Depends(require_permission("facebook_page.view"))):
    """The test chat's "customer" photo: stored like product images so the AI can download it."""
    # shortcut: the link expires in a day, so old test-chat photos stop showing in Conversations; fine for testing
    name = storage.upload_image(file.file.read(storage.MAX_BYTES + 1))
    return {"image_url": storage.image_url(name)}


@conversation_router.post("/voice", response_model=ChatVoice, status_code=201)
def upload_voice(file: UploadFile, current_user: User = Depends(require_permission("facebook_page.view"))):
    """The test chat's "customer" voice note: stored so the AI can download and transcribe it, like a Messenger one."""
    name = storage.upload_audio(file.file.read(storage.MAX_AUDIO_BYTES + 1))
    return {"audio_url": storage.image_url(name)}
