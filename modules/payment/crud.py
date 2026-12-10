"""Every write is one transaction. Payments lock their order, so two cannot both pay the same due."""

from decimal import Decimal
from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session

from core.soft_delete import select_active, soft_delete
from modules.order import crud as order_crud
from modules.order.models import CANCELLED
from modules.payment.models import Payment, PaymentMethod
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


def add_payment(
    session: Session,
    actor: User,
    order_uuid: str,
    method_uuid: str,
    amount: Decimal,
    transaction_id: Optional[str],
    phone: Optional[str],
    note: Optional[str],
) -> dict:
    order = order_crud.get_order(session, order_uuid, actor.organization_id, lock=True)
    if order.status == CANCELLED:
        raise HTTPException(status_code=400, detail="This order is cancelled")
    method = _get_method(session, method_uuid, actor.organization_id)
    if not method.is_active:
        raise HTTPException(status_code=400, detail=f"{method.name} is turned off")
    if method.requires_transaction_id and not transaction_id:
        raise HTTPException(status_code=422, detail=f"{method.name} needs a transaction ID")
    if method.requires_phone and not phone:
        raise HTTPException(status_code=422, detail=f"{method.name} needs a phone number")

    due = order.total - order_crud.paid_amount(session, order.id)
    if amount > due:
        raise HTTPException(status_code=400, detail=f"Only {due} is due")
    if transaction_id:
        used = select_active(Payment).where(
            Payment.method_id == method.id, Payment.transaction_id == transaction_id
        )
        if session.exec(used).first():
            raise HTTPException(
                status_code=409, detail=f"Transaction ID {transaction_id} is already recorded"
            )

    session.add(
        Payment(
            organization_id=actor.organization_id,
            order_id=order.id,
            method_id=method.id,
            method_name=method.name,
            amount=amount,
            transaction_id=transaction_id,
            phone=phone,
            note=note,
            created_by=actor.id,
        )
    )
    session.commit()
    session.refresh(order)
    return order_crud.order_details(session, order)


def remove_payment(session: Session, actor: User, order_uuid: str, payment_uuid: str) -> dict:
    order = order_crud.get_order(session, order_uuid, actor.organization_id, lock=True)
    payment = session.exec(
        select_active(Payment).where(Payment.uuid == payment_uuid, Payment.order_id == order.id)
    ).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    soft_delete(session, payment)
    session.commit()
    session.refresh(order)
    return order_crud.order_details(session, order)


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
