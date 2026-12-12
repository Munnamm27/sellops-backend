from typing import List

from fastapi import APIRouter, Depends
from sqlmodel import Session

import modules.payment.crud as crud
from api.v1.checkout.schema import PaymentLink
from api.v1.order.schema import OrderRead
from api.v1.payment.schema import MethodCreate, MethodRead, MethodUpdate, PaymentCreate
from core.database import get_session
from modules.auth.dependencies import require_permission
from modules.user.models import User

payment_method_router = APIRouter(prefix="/payment-methods", tags=["Payments"])
payment_router = APIRouter(prefix="/orders/{order_uuid}/payments", tags=["Payments"])


@payment_method_router.get("", response_model=List[MethodRead])
def read_methods(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("order.view")),
):
    return crud.list_methods(session, current_user.organization_id)


@payment_method_router.post("", response_model=MethodRead, status_code=201)
def create_method(
    data: MethodCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("payment_method.create")),
):
    return crud.create_method(session, current_user.organization_id, **data.model_dump())


@payment_method_router.patch("/{method_uuid}", response_model=MethodRead)
def update_method(
    method_uuid: str,
    data: MethodUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("payment_method.update")),
):
    changes = data.model_dump(exclude_unset=True)
    return crud.update_method(session, current_user.organization_id, method_uuid, changes)


@payment_method_router.delete("/{method_uuid}")
def delete_method(
    method_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("payment_method.delete")),
):
    return crud.delete_method(session, current_user.organization_id, method_uuid)


@payment_router.post("", response_model=OrderRead, status_code=201)
def add_payment(
    order_uuid: str,
    data: PaymentCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("payment.create")),
):
    return crud.add_payment(session, current_user, order_uuid, **data.model_dump())


@payment_router.post("/link", response_model=PaymentLink)
def payment_link(
    order_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("order.view")),
):
    """A link the customer pays the due on, without signing in; it expires (PAYMENT_LINK_HOURS)."""
    return crud.payment_link(session, current_user, order_uuid)


@payment_router.post("/{payment_uuid}/approve", response_model=OrderRead)
def approve_payment(
    order_uuid: str,
    payment_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("payment.approve")),
):
    return crud.approve_payment(session, current_user, order_uuid, payment_uuid)


@payment_router.post("/{payment_uuid}/reject", response_model=OrderRead)
def reject_payment(
    order_uuid: str,
    payment_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("payment.reject")),
):
    return crud.reject_payment(session, current_user, order_uuid, payment_uuid)


@payment_router.put("/{payment_uuid}/edit", response_model=OrderRead)
def edit_payment(
    order_uuid: str,
    payment_uuid: str,
    data: PaymentCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("payment.edit")),
):
    return crud.edit_payment(session, current_user, order_uuid, payment_uuid, **data.model_dump())


@payment_router.delete("/{payment_uuid}", response_model=OrderRead)
def remove_payment(
    order_uuid: str,
    payment_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("payment.delete")),
):
    return crud.remove_payment(session, current_user, order_uuid, payment_uuid)
