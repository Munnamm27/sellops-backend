from datetime import datetime
from decimal import Decimal
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints

from api.v1.common import PageMeta, Text
from api.v1.facebook_page.schema import PageId

SenderId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Short = Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]]


class CustomerMessage(BaseModel):
    text: Text = None
    image_url: Optional[Annotated[str, StringConstraints(max_length=2000)]] = None
    voice: bool = False  # the text is a transcript of voice notes


class ChatPage(BaseModel):
    page_id: str
    name: str


class TurnUsage(BaseModel):
    model: Short = None
    input_tokens: int = Field(0, ge=0)
    output_tokens: int = Field(0, ge=0)
    cost: Decimal = Field(Decimal(0), ge=0, max_digits=14, decimal_places=6)  # USD


class TurnCreate(BaseModel):
    page_id: PageId
    sender_id: SenderId
    channel: Literal["messenger", "playground"]
    customer: CustomerMessage
    replies: List[Annotated[str, StringConstraints(max_length=4000)]] = Field(default_factory=list, max_length=10)
    intent: Short = None
    customer_name: Short = None
    customer_phone: Short = None
    profile_name: Short = None
    # product photos sent after the replies, as stored file names (Product.image)
    reply_images: List[Annotated[str, StringConstraints(max_length=100)]] = Field(default_factory=list, max_length=10)
    usage: TurnUsage = TurnUsage()
    # the order this turn placed, if any
    order_uuid: Optional[Annotated[str, StringConstraints(max_length=36)]] = None


class ConversationRead(BaseModel):
    uuid: str
    page: ChatPage
    sender_id: str
    channel: str
    customer_name: Optional[str]
    customer_phone: Optional[str]
    profile_name: Optional[str]
    has_order: bool  # the AI placed an order in this chat
    last_message: Optional[str]
    last_message_at: datetime
    input_tokens: int
    output_tokens: int
    cost: Decimal


class ConversationList(BaseModel):
    items: List[ConversationRead]
    meta: PageMeta


class MessageRead(BaseModel):
    uuid: str
    role: Literal["customer", "bot"]
    text: Optional[str]
    image_url: Optional[str]
    voice: bool
    intent: Optional[str]
    model: Optional[str]
    input_tokens: int
    output_tokens: int
    cost: Decimal
    order_uuid: Optional[str]
    created_at: datetime


class MessageList(BaseModel):
    items: List[MessageRead]
    meta: PageMeta


class ChatPhoto(BaseModel):
    image_url: str  # temporary link, for the test chat to send as the customer's photo


class ChatVoice(BaseModel):
    audio_url: str  # temporary link, for the test chat to send as the customer's voice note


class ConversationStats(BaseModel):
    conversations: int  # chats with a message in the period
    converted: int  # of those, chats where the AI placed an order in the period
    orders: int  # orders the AI placed in the period
