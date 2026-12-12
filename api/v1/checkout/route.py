"""Public: the customer opens these from the payment link in their chat, without signing in.
{link} is the signed token from that link (see crud.payment_link)."""

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlmodel import Session

import modules.payment.crud as crud
from api.v1.checkout.schema import CheckoutDone, CheckoutFinish, CheckoutStarted, CheckoutSummary
from core.database import get_session
from modules.conversation.crud import tell_customer_about_payment
from modules.order.models import CONFIRMED

checkout_router = APIRouter(prefix="/checkout", tags=["Checkout"])


@checkout_router.get("/{link}", response_model=CheckoutSummary)
def read_checkout(link: str, session: Session = Depends(get_session)):
    return crud.checkout_summary(session, link)


@checkout_router.post("/{link}/start", response_model=CheckoutStarted)
def start_checkout(link: str, session: Session = Depends(get_session)):
    return crud.start_checkout(session, link)


@checkout_router.post("/finish", response_model=CheckoutDone)
def finish_checkout(data: CheckoutFinish, background_tasks: BackgroundTasks, session: Session = Depends(get_session)):
    order, payment, new = crud.finish_checkout(session, data.payment_id, data.phone)
    number = "#" + order.uuid[:8].upper()
    if new:
        confirmed = order.status == CONFIRMED
        background_tasks.add_task(tell_customer_about_payment, order.id, payment.amount, number, confirmed)
    return {"order_number": number, "amount": payment.amount, "transaction_id": payment.transaction_id}
