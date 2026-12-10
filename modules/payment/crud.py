"""Every write is one transaction. Payments lock their order, so two cannot both pay the same due."""

from decimal import Decimal
from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session

from core.base_model import utcnow
from core.soft_delete import select_active, soft_delete
from modules.order import crud as order_crud
from modules.order.models import CANCELLED, Order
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

    # pending payments take up room too, or approving them all could overpay
    others = [
        p
        for p in order_crud.payments_of(session, [order.id])
        if p.status != REJECTED and p.id != payment.id
    ]
    room = order.total - sum((p.amount for p in others), Decimal("0.00"))
    if amount > room:
        detail = f"Only {room} is due"
        if any(p.status == PENDING for p in others):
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
