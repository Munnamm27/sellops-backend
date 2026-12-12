from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

import modules.order.crud as crud
from api.v1.order.schema import (
    DeliveryCharges,
    DeliveryChargesUpdate,
    OrderCreate,
    OrderPage,
    OrderRead,
    OrderStats,
    Status,
)
from core.database import get_session
from modules.auth.dependencies import require_permission
from modules.order.models import CANCELLED, CONFIRMED, DELIVERED, SEND_TO_DELIVERY
from modules.user.models import User

order_router = APIRouter(prefix="/orders", tags=["Orders"])
delivery_charge_router = APIRouter(prefix="/delivery-charges", tags=["Delivery charges"])


@order_router.get("", response_model=OrderPage)
def read_orders(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    search: Optional[str] = Query(None, max_length=100),
    status: Optional[Status] = None,
    payment: Optional[Literal["needs_approval", "to_collect"]] = None,
    phone: Optional[str] = Query(None, pattern=r"^\+?\d{10,15}$"),
    # 8 characters at least, so a guess cannot list many orders
    number: Optional[str] = Query(None, pattern=r"^#?[0-9a-fA-F-]{8,36}$"),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("order.view")),
):
    return crud.list_orders(
        session, current_user.organization_id, page, limit, search, status, payment, phone, number
    )


@order_router.post("", response_model=OrderRead, status_code=201)
def create_order(
    data: OrderCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("order.create")),
):
    return crud.create_order(session=session, actor=current_user, **data.model_dump())


@order_router.get("/stats", response_model=OrderStats)
def read_stats(
    date_from: datetime,
    date_to: datetime,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("order.view")),
):
    """date_from is included, date_to is not. Send them with a timezone: a day starts at midnight where the shop is."""
    if date_from.tzinfo is None or date_to.tzinfo is None:
        raise HTTPException(status_code=422, detail="Dates need a timezone, e.g. 2026-12-01T00:00:00+06:00")
    if date_to <= date_from:
        raise HTTPException(status_code=422, detail="date_to must be after date_from")
    return crud.stats(session, current_user.organization_id, date_from, date_to)


@order_router.get("/{order_uuid}", response_model=OrderRead)
def read_order(
    order_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("order.view")),
):
    order = crud.get_order(session, order_uuid, current_user.organization_id)
    return crud.order_details(session, order)


@order_router.post("/{order_uuid}/confirm", response_model=OrderRead)
def confirm_order(
    order_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("order.confirm")),
):
    return crud.set_status(session, current_user, order_uuid, CONFIRMED)


@order_router.post("/{order_uuid}/send-to-delivery", response_model=OrderRead)
def send_order_to_delivery(
    order_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("order.send_to_delivery")),
):
    return crud.set_status(session, current_user, order_uuid, SEND_TO_DELIVERY)


@order_router.post("/{order_uuid}/deliver", response_model=OrderRead)
def deliver_order(
    order_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("order.deliver")),
):
    return crud.set_status(session, current_user, order_uuid, DELIVERED)


@order_router.post("/{order_uuid}/cancel", response_model=OrderRead)
def cancel_order(
    order_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("order.cancel")),
):
    return crud.set_status(session, current_user, order_uuid, CANCELLED)


@delivery_charge_router.get("", response_model=DeliveryCharges)
def read_delivery_charges(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("order.view")),
):
    return crud.get_delivery_charges(session, current_user.organization_id)


@delivery_charge_router.put("", response_model=DeliveryCharges)
def update_delivery_charges(
    data: DeliveryChargesUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("delivery_charge.update")),
):
    return crud.set_delivery_charges(session, current_user.organization_id, data.charges)
