import logging
from datetime import datetime
from decimal import Decimal
from typing import Optional

import httpx
from fastapi import HTTPException
from sqlalchemy import distinct, func, or_
from sqlmodel import Session, select

from core import storage
from core.base_model import utcnow
from core.config import settings
from core.database import engine
from core.pagination import paginate
from core.soft_delete import select_active, soft_delete
from modules.conversation.models import Conversation, ConversationMessage
from modules.facebook_page.models import FacebookPage
from modules.order.models import Order
from modules.product.models import Product
from modules.user.models import User

logger = logging.getLogger(__name__)


def record_turn(session: Session, actor: User, data: dict) -> dict:
    """Saves one turn: the customer's message, the agent's replies, and what the turn's LLM calls used."""
    page = session.exec(
        select_active(FacebookPage).where(
            FacebookPage.page_id == data["page_id"], FacebookPage.organization_id == actor.organization_id
        )
    ).first()
    if not page:
        raise HTTPException(status_code=404, detail="Page not found")
    order = None
    if data["order_uuid"]:
        order = session.exec(
            select_active(Order).where(Order.uuid == data["order_uuid"], Order.organization_id == actor.organization_id)
        ).first()
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")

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
            voice=customer["voice"],
            intent=data["intent"],
            created_at=now,
        )
    ]
    rows += [ConversationMessage(conversation_id=conversation.id, role="bot", text=text, created_at=now) for text in data["replies"]]
    rows += [
        ConversationMessage(conversation_id=conversation.id, role="bot", image=name, created_at=now)
        for name in _product_images(session, actor.organization_id, data["reply_images"])
    ]
    # the usage belongs to the reply it produced; a silent turn keeps it on the customer's message
    last = rows[-1]
    last.model, last.input_tokens, last.output_tokens, last.cost = usage["model"], usage["input_tokens"], usage["output_tokens"], cost
    last.order_id = order.id if order else None
    session.add_all(rows)

    conversation.channel = data["channel"]
    conversation.customer_name = data["customer_name"] or conversation.customer_name
    conversation.customer_phone = data["customer_phone"] or conversation.customer_phone
    conversation.profile_name = data["profile_name"] or conversation.profile_name
    conversation.last_message = last.text or ("(photo)" if last.image_url or last.image else None)
    conversation.last_message_at = now
    conversation.input_tokens += usage["input_tokens"]
    conversation.output_tokens += usage["output_tokens"]
    conversation.cost += cost
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    return details(session, conversation)


def _product_images(session: Session, organization_id: int, names: list) -> list:
    """Only this shop's product photos, in the order sent; one that changed since the search is left out."""
    if not names:
        return []
    products = session.exec(select_active(Product).where(Product.organization_id == organization_id, Product.image.in_(names))).all()
    known = {p.image for p in products}
    return [name for name in names if name in known]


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
            or_(
                Conversation.customer_name.ilike(like),
                Conversation.profile_name.ilike(like),
                Conversation.customer_phone.ilike(like),
                Conversation.sender_id.ilike(like),
            )
        )
    result = paginate(session, statement.order_by(Conversation.last_message_at.desc(), Conversation.id.desc()), page, limit)
    result["items"] = [details(session, c) for c in result["items"]]
    return result


def forget_in_ai(page_id: str, sender_id: str) -> None:
    """The agent's memory of the chat lives in sellops-ai: it starts the customer over, keeping old checkpoints."""
    if not settings.bot_service_secret:
        raise HTTPException(status_code=503, detail="BOT_SERVICE_SECRET is not set, so the AI agent cannot be told to forget")
    try:
        response = httpx.post(
            f"{settings.ai_service_url}/threads/forget",
            json={"page_id": page_id, "sender_id": sender_id},
            headers={"X-Bot-Secret": settings.bot_service_secret},
            timeout=15,
        )
        response.raise_for_status()
    except httpx.HTTPError:
        logger.exception("The AI agent did not forget %s on page %s", sender_id, page_id)
        raise HTTPException(status_code=502, detail="The AI agent could not be reached, so nothing was deleted. Try again.")


def tell_customer_about_payment(order_id: int, amount, order_number: str, confirmed: bool) -> None:
    """Runs after the payment is saved: it messages the chat that placed the order and keeps the message
    in the chat's history. A failure is only logged, the payment stays recorded."""
    text = f"✅ অর্ডার {order_number} এর ৳{amount:,.2f} পেমেন্ট পেয়েছি।"
    text += " আপনার অর্ডারটি কনফার্ম করা হয়েছে। ধন্যবাদ!" if confirmed else " ধন্যবাদ!"
    with Session(engine) as session:
        conversation = session.exec(
            select_active(Conversation)
            .join(ConversationMessage, ConversationMessage.conversation_id == Conversation.id)
            .where(ConversationMessage.order_id == order_id)
        ).first()
        if not conversation:
            return  # placed by staff, not in a chat
        page = session.get(FacebookPage, conversation.facebook_page_id)
        now = utcnow()
        session.add(ConversationMessage(conversation_id=conversation.id, role="bot", text=text, created_at=now))
        conversation.last_message, conversation.last_message_at = text, now
        session.add(conversation)
        session.commit()
        if conversation.channel != "messenger" or not settings.bot_service_secret:
            return  # the test chat has nobody to send to
        try:
            httpx.post(
                f"{settings.ai_service_url}/threads/notify",
                json={"page_id": page.page_id, "sender_id": conversation.sender_id, "text": text},
                headers={"X-Bot-Secret": settings.bot_service_secret},
                timeout=15,
            ).raise_for_status()
        except httpx.HTTPError:
            logger.exception("Could not tell %s on page %s about their payment", conversation.sender_id, page.page_id)


def delete_conversation(session: Session, actor: User, conversation_uuid: str) -> dict:
    """Soft-deletes the chat and its messages. The AI forgets first: if it can't, nothing is deleted."""
    conversation = session.exec(
        select_active(Conversation).where(Conversation.uuid == conversation_uuid, Conversation.organization_id == actor.organization_id)
    ).first()
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    page = session.get(FacebookPage, conversation.facebook_page_id)
    forget_in_ai(page.page_id, conversation.sender_id)
    for message in session.exec(select_active(ConversationMessage).where(ConversationMessage.conversation_id == conversation.id)):
        soft_delete(session, message)
    soft_delete(session, conversation)
    session.commit()
    return {"message": "Conversation deleted"}


def list_messages(session: Session, organization_id: int, conversation_uuid: str, page: int, limit: int) -> dict:
    """Newest first, so page 1 is the end of the chat."""
    conversation = session.exec(
        select_active(Conversation).where(Conversation.uuid == conversation_uuid, Conversation.organization_id == organization_id)
    ).first()
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    statement = select_active(ConversationMessage).where(ConversationMessage.conversation_id == conversation.id)
    result = paginate(session, statement.order_by(ConversationMessage.id.desc()), page, limit)
    result["items"] = [message_details(session, m) for m in result["items"]]
    return result


def message_details(session: Session, message: ConversationMessage) -> dict:
    order = session.get(Order, message.order_id) if message.order_id else None
    image_url = storage.image_url(message.image) if message.image else message.image_url
    return {**message.model_dump(), "image_url": image_url, "order_uuid": order.uuid if order else None}


def stats(session: Session, organization_id: int, date_from: datetime, date_to: datetime) -> dict:
    """Chats with a message in [date_from, date_to), and how many of them the AI turned into orders."""
    in_range = (
        select_active(ConversationMessage)
        .join(Conversation, Conversation.id == ConversationMessage.conversation_id)
        .where(
            Conversation.organization_id == organization_id,
            ConversationMessage.created_at >= date_from,
            ConversationMessage.created_at < date_to,
        )
        .subquery()
    )
    conversations, converted, orders = session.exec(
        select(
            func.count(distinct(in_range.c.conversation_id)),
            func.count(distinct(in_range.c.conversation_id)).filter(in_range.c.order_id.is_not(None)),
            func.count(distinct(in_range.c.order_id)),
        )
    ).one()
    return {"conversations": conversations, "converted": converted, "orders": orders}


def details(session: Session, conversation: Conversation) -> dict:
    page = session.get(FacebookPage, conversation.facebook_page_id)
    has_order = session.exec(
        select(
            select_active(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation.id, ConversationMessage.order_id.is_not(None))
            .exists()
        )
    ).one()
    return {**conversation.model_dump(), "page": {"page_id": page.page_id, "name": page.name}, "has_order": has_order}
