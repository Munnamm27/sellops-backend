from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import DateTime
from sqlmodel import Field

from core.base_model import BaseTable, unique_active


class Conversation(BaseTable, table=True):
    """One customer's chat with one Facebook page, with running AI usage totals."""

    __tablename__ = "conversations"
    __table_args__ = (unique_active("uq_conversations_page_sender", "facebook_page_id", "sender_id"),)

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    facebook_page_id: int = Field(foreign_key="facebook_pages.id", index=True)
    sender_id: str = Field(index=True)  # the customer's Messenger id for this page
    channel: str  # messenger, or playground for the test chat
    customer_name: Optional[str] = None  # learned while taking an order
    profile_name: Optional[str] = None  # the name on the customer's Facebook profile
    customer_phone: Optional[str] = None
    last_message: Optional[str] = None
    last_message_at: datetime = Field(sa_type=DateTime(timezone=True), index=True)
    input_tokens: int = 0
    output_tokens: int = 0
    cost: Decimal = Field(default=Decimal(0), max_digits=14, decimal_places=6)  # USD


class ConversationMessage(BaseTable, table=True):
    __tablename__ = "conversation_messages"

    conversation_id: int = Field(foreign_key="conversations.id", index=True)
    role: str  # customer or bot
    text: Optional[str] = None
    image_url: Optional[str] = None  # the customer's photo, as Messenger linked it
    voice: bool = False  # on customer messages: sent as voice notes; text is what the AI heard
    image: Optional[str] = None  # on bot replies: a product photo's stored file name (see core.storage)
    intent: Optional[str] = None  # on customer messages: how the router read it
    # on bot replies: every LLM call of the turn that produced it (router, form filling, reply...)
    model: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost: Decimal = Field(default=Decimal(0), max_digits=14, decimal_places=6)  # USD
    # on the bot reply of the turn that placed an order: counts the chat as converted
    order_id: Optional[int] = Field(default=None, foreign_key="orders.id", index=True)
