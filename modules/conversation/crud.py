from decimal import Decimal
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import or_
from sqlmodel import Session

from core.base_model import utcnow
from core.pagination import paginate
from core.soft_delete import select_active
from modules.conversation.models import Conversation, ConversationMessage
from modules.facebook_page.models import FacebookPage
from modules.user.models import User


def record_turn(session: Session, actor: User, data: dict) -> dict:
    """Saves one turn: the customer's message, the agent's replies, and what the turn's LLM calls used."""
    page = session.exec(
        select_active(FacebookPage).where(
            FacebookPage.page_id == data["page_id"], FacebookPage.organization_id == actor.organization_id
        )
    ).first()
    if not page:
        raise HTTPException(status_code=404, detail="Page not found")

    now = utcnow()
    conversation = session.exec(
        select_active(Conversation)
        .where(Conversation.facebook_page_id == page.id, Conversation.sender_id == data["sender_id"])
        .with_for_update()
    ).first()
    if not conversation:
        # shortcut: two first messages from one customer at the same instant hit the unique index (500); fine at chat speed
        conversation = Conversation(
            organization_id=actor.organization_id,
            facebook_page_id=page.id,
            sender_id=data["sender_id"],
            channel=data["channel"],
            last_message_at=now,
        )
        session.add(conversation)
        session.flush()

    usage = data["usage"]
    cost = Decimal(str(usage["cost"]))
    customer = data["customer"]
    rows = [
        ConversationMessage(
            conversation_id=conversation.id,
            role="customer",
            text=customer["text"],
            image_url=customer["image_url"],
            intent=data["intent"],
            created_at=now,
        )
    ]
    rows += [ConversationMessage(conversation_id=conversation.id, role="bot", text=text, created_at=now) for text in data["replies"]]
    # the usage belongs to the reply it produced; a silent turn keeps it on the customer's message
    last = rows[-1]
    last.model, last.input_tokens, last.output_tokens, last.cost = usage["model"], usage["input_tokens"], usage["output_tokens"], cost
    session.add_all(rows)

    conversation.channel = data["channel"]
    conversation.customer_name = data["customer_name"] or conversation.customer_name
    conversation.customer_phone = data["customer_phone"] or conversation.customer_phone
    conversation.last_message = last.text or ("(photo)" if last.image_url else None)
    conversation.last_message_at = now
    conversation.input_tokens += usage["input_tokens"]
    conversation.output_tokens += usage["output_tokens"]
    conversation.cost += cost
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    return details(session, conversation)


def list_conversations(
    session: Session, organization_id: int, page: int, limit: int, page_id: Optional[str] = None, search: Optional[str] = None
) -> dict:
    statement = (
        select_active(Conversation)
        .join(FacebookPage, FacebookPage.id == Conversation.facebook_page_id)
        .where(Conversation.organization_id == organization_id)
    )
    if page_id:
        statement = statement.where(FacebookPage.page_id == page_id)
    if search:
        like = f"%{search}%"
        statement = statement.where(
            or_(Conversation.customer_name.ilike(like), Conversation.customer_phone.ilike(like), Conversation.sender_id.ilike(like))
        )
    result = paginate(session, statement.order_by(Conversation.last_message_at.desc(), Conversation.id.desc()), page, limit)
    result["items"] = [details(session, c) for c in result["items"]]
    return result


def list_messages(session: Session, organization_id: int, conversation_uuid: str, page: int, limit: int) -> dict:
    """Newest first, so page 1 is the end of the chat."""
    conversation = session.exec(
        select_active(Conversation).where(Conversation.uuid == conversation_uuid, Conversation.organization_id == organization_id)
    ).first()
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    statement = select_active(ConversationMessage).where(ConversationMessage.conversation_id == conversation.id)
    return paginate(session, statement.order_by(ConversationMessage.id.desc()), page, limit)


def details(session: Session, conversation: Conversation) -> dict:
    page = session.get(FacebookPage, conversation.facebook_page_id)
    return {**conversation.model_dump(), "page": {"page_id": page.page_id, "name": page.name}}
