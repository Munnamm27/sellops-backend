"""Online checkout. A gateway does two things, the way bKash tokenized checkout does:
create (start a payment for an order and amount) and execute (confirm it after the customer paid).
For real bKash, add a class that calls its create/execute APIs (merchantInvoiceNumber = order uuid,
execute returns trxID and customerMsisdn) and set PAYMENT_GATEWAY to it."""

import hashlib
import secrets
from datetime import timedelta
from decimal import Decimal
from typing import NamedTuple, Optional

import jwt
from fastapi import HTTPException

from core.base_model import utcnow
from core.config import settings

AUDIENCE = "fake-bkash"  # an access token check without this audience refuses it, so it cannot sign anyone in


class Paid(NamedTuple):
    order_uuid: str
    amount: Decimal
    transaction_id: str
    phone: Optional[str]


class FakeBkash:
    """No money moves: any phone and PIN pass. The payment page shows its own bKash-style popup."""

    method_name = "bKash Gateway"

    def create(self, order_uuid: str, amount: Decimal) -> dict:
        claims = {
            "aud": AUDIENCE,
            "order": order_uuid,
            "amount": str(amount),
            "exp": utcnow() + timedelta(minutes=15),
            "nonce": secrets.token_hex(8),
        }
        return {"payment_id": jwt.encode(claims, settings.jwt_secret, algorithm="HS256"), "redirect_url": None}

    def execute(self, payment_id: str, phone: Optional[str] = None) -> Paid:
        try:
            claims = jwt.decode(payment_id, settings.jwt_secret, algorithms=["HS256"], audience=AUDIENCE)
        except jwt.InvalidTokenError:
            raise HTTPException(status_code=400, detail="This payment has expired. Please start again.")
        # the same payment_id always gives the same trx ID, so it is recorded once
        transaction_id = hashlib.sha256(payment_id.encode()).hexdigest()[:10].upper()
        return Paid(claims["order"], Decimal(claims["amount"]), transaction_id, phone)


GATEWAYS = {"fake_bkash": FakeBkash()}


def gateway():
    if settings.payment_gateway == "fake_bkash" and settings.env != "dev":
        # anyone could mark orders paid with any PIN
        raise HTTPException(status_code=503, detail="Online payment is not available yet")
    return GATEWAYS[settings.payment_gateway]
