"""Every write is one transaction. Payments lock their order, so two cannot both pay the same due."""

from datetime import timedelta
from decimal import Decimal
from typing import Optional, Tuple

import jwt
from fastapi import HTTPException
from sqlmodel import Session

from core.base_model import utcnow
from core.config import settings
from core.soft_delete import select_active, soft_delete
from modules.order import crud as order_crud
from modules.facebook_page.crud import ensure_bot_user
from modules.order.models import CANCELLED, CONFIRMED, PLACED, Order
from modules.organization.models import Organization
from modules.payment.gateway import gateway
from modules.payment.models import APPROVED, PENDING, REJECTED, Payment, PaymentMethod
from modules.user.models import User


def list_methods(session: Session, organization_id: int):
    return session.exec(
        select_active(PaymentMethod)
        .where(PaymentMethod.organization_id == organization_id)
        .order_by(PaymentMethod.name)
    ).all()


def create_method(session: Session, organization_id: int, **fields) -> PaymentMethod:
    _ensure_name_free(session, organization_id, fields["name"])
    method = PaymentMethod(organization_id=organization_id, **fields)
    session.add(method)
    session.commit()
    session.refresh(method)
    return method


def update_method(
    session: Session, organization_id: int, method_uuid: str, changes: dict
) -> PaymentMethod:
    method = _get_method(session, method_uuid, organization_id, lock=True)
    if changes.get("name", method.name) != method.name:
        _ensure_name_free(session, organization_id, changes["name"])
    method.sqlmodel_update(changes)
    session.add(method)
    session.commit()
    session.refresh(method)
    return method


def delete_method(session: Session, organization_id: int, method_uuid: str) -> dict:
    """Payments already made with it keep its name."""
    soft_delete(session, _get_method(session, method_uuid, organization_id, lock=True))
    session.commit()
    return {"message": "Payment method deleted"}


def add_payment(session: Session, actor: User, order_uuid: str, **fields) -> dict:
    """The payment waits for approval."""
    order = order_crud.get_order(session, order_uuid, actor.organization_id, lock=True)
    payment = Payment(organization_id=actor.organization_id, order_id=order.id, created_by=actor.id)
    _fill(session, order, payment, **fields)
    return _saved(session, order, payment)


def edit_payment(
    session: Session, actor: User, order_uuid: str, payment_uuid: str, **fields
) -> dict:
    order = order_crud.get_order(session, order_uuid, actor.organization_id, lock=True)
    payment = _get_pending(session, order, payment_uuid)
    _fill(session, order, payment, **fields)
    return _saved(session, order, payment)


def approve_payment(session: Session, actor: User, order_uuid: str, payment_uuid: str) -> dict:
    order = order_crud.get_order(session, order_uuid, actor.organization_id, lock=True)
    if order.status == CANCELLED:
        raise HTTPException(status_code=400, detail="This order is cancelled")
    return _review(session, actor, order, payment_uuid, APPROVED)


def reject_payment(session: Session, actor: User, order_uuid: str, payment_uuid: str) -> dict:
    order = order_crud.get_order(session, order_uuid, actor.organization_id, lock=True)
    return _review(session, actor, order, payment_uuid, REJECTED)


def remove_payment(session: Session, actor: User, order_uuid: str, payment_uuid: str) -> dict:
    order = order_crud.get_order(session, order_uuid, actor.organization_id, lock=True)
    payment = _get_payment(session, order, payment_uuid)
    soft_delete(session, payment)
    session.commit()
    session.refresh(order)
    return order_crud.order_details(session, order)


def _fill(
    session: Session,
    order: Order,
    payment: Payment,
    method_uuid: str,
    amount: Decimal,
    transaction_id: Optional[str],
    phone: Optional[str],
    note: Optional[str],
) -> None:
    """Checks the details and puts them on a new or pending payment."""
    if order.status == CANCELLED:
        raise HTTPException(status_code=400, detail="This order is cancelled")
    method = _get_method(session, method_uuid, order.organization_id)
    # a pending payment may keep a method that was turned off after it was recorded
    if not method.is_active and method.id != payment.method_id:
        raise HTTPException(status_code=400, detail=f"{method.name} is turned off")
    if method.requires_transaction_id and not transaction_id:
        raise HTTPException(status_code=422, detail=f"{method.name} needs a transaction ID")
    if method.requires_phone and not phone:
        raise HTTPException(status_code=422, detail=f"{method.name} needs a phone number")

    room, waiting = _room(session, order, payment)
    if amount > room:
        detail = f"Only {room} is due"
        if waiting:
            detail += " after the payments waiting for approval"
        raise HTTPException(status_code=400, detail=detail)
    if transaction_id:
        used = select_active(Payment).where(
            Payment.method_id == method.id,
            Payment.transaction_id == transaction_id,
            Payment.status != REJECTED,
            Payment.uuid != payment.uuid,
        )
        if session.exec(used).first():
            raise HTTPException(
                status_code=409, detail=f"Transaction ID {transaction_id} is already recorded"
            )

    payment.method_id = method.id
    payment.method_name = method.name
    payment.amount = amount
    payment.transaction_id = transaction_id
    payment.phone = phone
    payment.note = note


def _room(session: Session, order: Order, payment: Optional[Payment] = None):
    """What may still be paid, and whether payments wait for approval.
    Pending payments take up room too, or approving them all could overpay."""
    others = [
        p
        for p in order_crud.payments_of(session, [order.id])
        if p.status != REJECTED and (payment is None or p.id != payment.id)
    ]
    room = order.total - sum((p.amount for p in others), Decimal("0.00"))
    return room, any(p.status == PENDING for p in others)


def _review(session: Session, actor: User, order: Order, payment_uuid: str, status: str) -> dict:
    payment = _get_pending(session, order, payment_uuid)
    payment.status = status
    payment.reviewed_by = actor.id
    payment.reviewed_at = utcnow()
    return _saved(session, order, payment)


def _saved(session: Session, order: Order, payment: Payment) -> dict:
    session.add(payment)
    session.commit()
    session.refresh(order)
    return order_crud.order_details(session, order)


def _get_payment(session: Session, order: Order, payment_uuid: str) -> Payment:
    payment = session.exec(
        select_active(Payment).where(Payment.uuid == payment_uuid, Payment.order_id == order.id)
    ).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    return payment


def _get_pending(session: Session, order: Order, payment_uuid: str) -> Payment:
    payment = _get_payment(session, order, payment_uuid)
    if payment.status != PENDING:
        raise HTTPException(status_code=400, detail=f"This payment is already {payment.status}")
    return payment


def _get_method(
    session: Session, method_uuid: str, organization_id: int, lock: bool = False
) -> PaymentMethod:
    statement = select_active(PaymentMethod).where(
        PaymentMethod.uuid == method_uuid, PaymentMethod.organization_id == organization_id
    )
    if lock:
        statement = statement.with_for_update()
    method = session.exec(statement).first()
    if not method:
        raise HTTPException(status_code=404, detail="Payment method not found")
    return method


def _ensure_name_free(session: Session, organization_id: int, name: str) -> None:
    statement = select_active(PaymentMethod).where(
        PaymentMethod.organization_id == organization_id, PaymentMethod.name == name
    )
    if session.exec(statement).first():
        raise HTTPException(status_code=409, detail=f"There is already a method called '{name}'")


# Online checkout. Staff or the bot ask for a signed link; the customer's page has only that link.

LINK_AUDIENCE = "payment-link"  # an access token check refuses this audience, so a link cannot sign anyone in
# before the courier has it: after that a cash-on-delivery customer would pay twice
PAYABLE = (PLACED, CONFIRMED)


def payment_link(session: Session, actor: User, order_uuid: str) -> dict:
    order = order_crud.get_order(session, order_uuid, actor.organization_id)
    _ensure_payable(session, order)
    gateway()  # no link while online payment is unavailable: the customer would hit a dead page
    expires_at = utcnow() + timedelta(hours=settings.payment_link_hours)
    claims = {"aud": LINK_AUDIENCE, "order": order.uuid, "exp": expires_at}
    token = jwt.encode(claims, settings.jwt_secret, algorithm="HS256")
    return {"url": f"{settings.payment_page_url}?t={token}", "amount": _room(session, order)[0], "expires_at": expires_at}


def checkout_summary(session: Session, link: str) -> dict:
    """What the payment page shows: never the customer's address or phone."""
    order = _linked_order(session, link)
    room, waiting = _room(session, order)
    return {
        "shop": session.get(Organization, order.organization_id).name,
        "order_number": "#" + order.uuid[:8].upper(),
        "amount": room,
        "closed": _why_not_payable(session, order),
        "waiting_for_approval": waiting,
    }


def start_checkout(session: Session, link: str) -> dict:
    """The amount is fixed here, from the order: the customer cannot change it."""
    order = _linked_order(session, link)
    _ensure_payable(session, order)
    room, _ = _room(session, order)
    return {"amount": room, **gateway().create(order.uuid, room)}


def finish_checkout(session: Session, payment_id: str, phone: Optional[str]) -> Tuple[Order, Payment, bool]:
    """Records what the gateway confirmed, approved, by the shop's bot user.
    Returns (order, payment, new): a repeated callback finds the payment already there."""
    chosen = gateway()
    paid = chosen.execute(payment_id, phone=phone)
    order = session.exec(select_active(Order).where(Order.uuid == paid.order_uuid).with_for_update()).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    method = _gateway_method(session, order.organization_id)
    done = method and session.exec(
        select_active(Payment).where(
            Payment.method_id == method.id,
            Payment.transaction_id == paid.transaction_id,
            Payment.status == APPROVED,
        )
    ).first()
    if done:
        return order, done, False
    # checked again under the lock: staff may have shipped or cancelled it while the customer was paying
    _ensure_payable(session, order)

    if not method:
        # shortcut: two shops' first online payments at once can collide on the name index (409); retry works
        method = PaymentMethod(
            organization_id=order.organization_id,
            name=chosen.method_name,
            requires_transaction_id=True,
        )
        session.add(method)
        session.flush()
    bot = ensure_bot_user(session, order.organization_id, order.created_by)
    payment = Payment(
        organization_id=order.organization_id,
        order_id=order.id,
        created_by=bot.id,
        status=APPROVED,
        reviewed_by=bot.id,
        reviewed_at=utcnow(),
    )
    _fill(session, order, payment, method.uuid, paid.amount, paid.transaction_id, paid.phone, "Paid online")
    session.add(payment)
    session.flush()
    approved = sum((p.amount for p in order_crud.payments_of(session, [order.id]) if p.status == APPROVED), Decimal("0.00"))
    if order.status == PLACED and approved >= order.total:
        order.status = CONFIRMED  # paid in full online: nothing left for staff to check
        session.add(order)
    session.commit()
    session.refresh(order)
    session.refresh(payment)
    return order, payment, True


def _why_not_payable(session: Session, order: Order) -> Optional[str]:
    if order.status == CANCELLED:
        return "This order is cancelled"
    if order.status not in PAYABLE:
        return "This order is already with the courier. Please pay the delivery person."
    method = _gateway_method(session, order.organization_id)
    if method and not method.is_active:
        return "This shop has turned off online payment"
    if _room(session, order)[0] <= 0:
        return "Nothing is due on this order"
    return None


def _ensure_payable(session: Session, order: Order) -> None:
    reason = _why_not_payable(session, order)
    if reason:
        raise HTTPException(status_code=400, detail=reason)


def _linked_order(session: Session, link: str) -> Order:
    try:
        claims = jwt.decode(link, settings.jwt_secret, algorithms=["HS256"], audience=LINK_AUDIENCE)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=410, detail="This payment link has expired. Ask the shop for a new one.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=404, detail="This payment link is not valid. Ask the shop for a new one.")
    order = session.exec(select_active(Order).where(Order.uuid == claims["order"])).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


def _gateway_method(session: Session, organization_id: int) -> Optional[PaymentMethod]:
    """Made on the first online payment; staff may turn it off to stop online payments."""
    return session.exec(
        select_active(PaymentMethod).where(
            PaymentMethod.organization_id == organization_id,
            PaymentMethod.name == gateway().method_name,
        )
    ).first()
