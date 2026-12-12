from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel

from api.v1.common import Phone


class CheckoutSummary(BaseModel):
    shop: str
    order_number: str
    amount: Decimal  # what is left to pay
    closed: Optional[str]  # why it cannot be paid online, if it cannot
    waiting_for_approval: bool


class CheckoutStarted(BaseModel):
    amount: Decimal
    payment_id: str
    redirect_url: Optional[str]  # the gateway's own page; None when the payment page shows the gateway itself


class CheckoutFinish(BaseModel):
    payment_id: str
    phone: Optional[Phone] = None  # the fake gateway only: real bKash reports the payer itself


class CheckoutDone(BaseModel):
    order_number: str
    amount: Decimal
    transaction_id: str


class PaymentLink(BaseModel):
    url: str
    amount: Decimal
    expires_at: datetime
