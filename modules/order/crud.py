"""Every write is one transaction.

Stock: placing an order reserves it, sending it to delivery takes it off the shelf,
cancelling gives it back. Variant rows are locked in id order so two orders cannot deadlock.
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List, Optional

from fastapi import HTTPException
from sqlmodel import Session, func, or_, select

from core.base_model import utcnow
from core.pagination import paginate
from core.soft_delete import select_active, soft_delete
from modules.order.districts import DISTRICTS
from modules.order.models import (
    CANCELLED,
    DEFAULT_DISTRICT,
    DELIVERED,
    DELIVERY_DAYS_DHAKA,
    DELIVERY_DAYS_OUTSIDE_DHAKA,
    NEXT_STATUSES,
    SEND_TO_DELIVERY,
    DeliveryCharge,
    Order,
    OrderItem,
)
from modules.organization.models import Organization
from modules.payment.models import APPROVED, PENDING, REJECTED, Payment, PaymentMethod
from modules.product.models import Product, ProductVariant
from modules.stock import crud as stock_crud
from modules.stock.models import RETURN, SALE
from modules.user.models import User


def create_order(session: Session, actor: User, items: List[dict], **details) -> dict:
    """Reserves every item and saves the order, or does neither."""
    quantities = {i["variant_uuid"]: i["quantity"] for i in items}
    variants = session.exec(
        select_active(ProductVariant)
        .where(
            ProductVariant.uuid.in_(quantities),
            ProductVariant.organization_id == actor.organization_id,
        )
        .order_by(ProductVariant.id)
        .with_for_update()
    ).all()
    if len(variants) != len(quantities):
        raise HTTPException(status_code=404, detail="An item is no longer available")

    lines = []
    for variant in variants:
        product = session.get(Product, variant.product_id)
        quantity = quantities[variant.uuid]
        label = f"{product.name} ({variant.name})"
        if not product.is_active:
            raise HTTPException(status_code=400, detail=f"{label} is not on sale")
        available = variant.stock_quantity - variant.reserved_quantity
        if quantity > available:
            raise HTTPException(status_code=400, detail=f"Only {available} of {label} available")
        variant.reserved_quantity += quantity
        session.add(variant)
        lines.append(
            OrderItem(
                organization_id=actor.organization_id,
                variant_id=variant.id,
                product_name=product.name,
                variant_name=variant.name,
                unit_price=variant.discounted_price,
                quantity=quantity,
            )
        )

    subtotal = sum((line.unit_price * line.quantity for line in lines), Decimal(0))
    charge = _charge_for(session, actor.organization_id, details["district"])
    order = Order(
        organization_id=actor.organization_id,
        created_by=actor.id,
        subtotal=subtotal,
        delivery_charge=charge,
        total=subtotal + charge,
        estimated_delivery_date=estimated_delivery(today_in_bangladesh(), details["district"]),
        **details,
    )
    session.add(order)
    session.flush()
    for line in lines:
        line.order_id = order.id
        session.add(line)
    session.commit()
    session.refresh(order)
    return order_details(session, order)


# Bangladesh has no daylight saving: a fixed offset needs no time zone database in the container
BANGLADESH = timezone(timedelta(hours=6))


def today_in_bangladesh() -> date:
    return utcnow().astimezone(BANGLADESH).date()


def estimated_delivery(ordered_on: date, district: str) -> date:
    days = DELIVERY_DAYS_DHAKA if district == "Dhaka" else DELIVERY_DAYS_OUTSIDE_DHAKA
    return ordered_on + timedelta(days=days)


def set_status(session: Session, actor: User, order_uuid: str, status: str) -> dict:
    order = get_order(session, order_uuid, actor.organization_id, lock=True)
    if status not in NEXT_STATUSES[order.status]:
        raise HTTPException(
            status_code=400, detail=f"A {_words(order.status)} order cannot become {_words(status)}"
        )
    shipped = order.status == SEND_TO_DELIVERY
    if status == SEND_TO_DELIVERY or status == CANCELLED:
        note = f"Order #{order.uuid[:8].upper()}"
        for item in sorted(_items(session, [order.id]), key=lambda i: i.variant_id):
            # no select_active: stock of an item deleted after shipping can still come back
            variant = session.exec(
                select(ProductVariant).where(ProductVariant.id == item.variant_id).with_for_update()
            ).one()
            if status == SEND_TO_DELIVERY:
                variant.reserved_quantity -= item.quantity
                stock_crud.record_movement(
                    session, variant, SALE, -item.quantity, actor.id, note, order.id
                )
            elif shipped:
                stock_crud.record_movement(
                    session, variant, RETURN, item.quantity, actor.id, note, order.id
                )
            else:
                variant.reserved_quantity -= item.quantity
                session.add(variant)
    order.status = status
    session.add(order)
    session.commit()
    session.refresh(order)
    return order_details(session, order)


def get_order(session: Session, order_uuid: str, organization_id: int, lock: bool = False) -> Order:
    statement = select_active(Order).where(
        Order.uuid == order_uuid, Order.organization_id == organization_id
    )
    if lock:
        statement = statement.with_for_update()
    order = session.exec(statement).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


def order_details(session: Session, order: Order) -> dict:
    return _with_relations(session, [order])[0]


def stats(session: Session, organization_id: int, date_from: datetime, date_to: datetime) -> dict:
    """Orders placed in [date_from, date_to): how many in each status now, and revenue without cancelled ones."""
    rows = session.exec(
        select(Order.status, func.count(), func.coalesce(func.sum(Order.total), 0))
        .where(
            Order.organization_id == organization_id,
            Order.deleted_at.is_(None),
            Order.created_at >= date_from,
            Order.created_at < date_to,
        )
        .group_by(Order.status)
    ).all()
    by_status = {status: 0 for status in NEXT_STATUSES}
    revenue = Decimal(0)
    for status, count, total in rows:
        by_status[status] = count
        if status != CANCELLED:
            revenue += total
    return {"orders": sum(by_status.values()), "revenue": revenue, "by_status": by_status}


def list_orders(
    session: Session,
    organization_id: int,
    page: int,
    limit: int,
    search: Optional[str] = None,
    status: Optional[str] = None,
    payment: Optional[str] = None,
    phone: Optional[str] = None,
    number: Optional[str] = None,
) -> dict:
    """payment: needs_approval = has a pending payment;
    to_collect = delivered, with money not yet recorded.
    phone: the customer's number, matched on its last 10 digits,
    so 017..., 88017... and +88017... agree.
    number: the order number shown to customers, the start of the uuid (#2E5172B0)."""
    statement = select_active(Order).where(Order.organization_id == organization_id)
    if phone:
        statement = statement.where(Order.customer_phone.endswith(phone[-10:], autoescape=True))
    if number:
        statement = statement.where(Order.uuid.istartswith(number.lstrip("#"), autoescape=True))
    if search:
        statement = statement.where(
            or_(
                Order.customer_name.icontains(search, autoescape=True),
                Order.customer_phone.contains(search, autoescape=True),
                Order.uuid.istartswith(search.lstrip("#"), autoescape=True),
            )
        )
    if status:
        statement = statement.where(Order.status == status)
    if payment == "needs_approval":
        pending = select_active(Payment).where(
            Payment.order_id == Order.id, Payment.status == PENDING
        )
        statement = statement.where(pending.exists())
    elif payment == "to_collect":
        recorded = (
            select(func.coalesce(func.sum(Payment.amount), 0))
            .where(
                Payment.order_id == Order.id,
                Payment.status != REJECTED,
                Payment.deleted_at.is_(None),
            )
            .scalar_subquery()
        )
        statement = statement.where(Order.status == DELIVERED, recorded < Order.total)
    result = paginate(session, statement.order_by(Order.id.desc()), page, limit)
    result["items"] = _with_relations(session, result["items"])
    return result


def get_delivery_charges(session: Session, organization_id: int) -> dict:
    charges = {d: row.charge for d, row in _charge_rows(session, organization_id).items()}
    return {
        "default_charge": charges.get(DEFAULT_DISTRICT),
        "districts": [{"district": d, "charge": charges.get(d)} for d in DISTRICTS],
    }


def set_delivery_charges(
    session: Session, organization_id: int, charges: Dict[str, Optional[Decimal]]
) -> dict:
    """Changes only the districts given; None removes that district's own charge."""
    # one editor at a time, so two requests cannot both insert the same district
    session.exec(
        select(Organization).where(Organization.id == organization_id).with_for_update()
    ).one()
    rows = _charge_rows(session, organization_id)
    for district, charge in charges.items():
        row = rows.get(district)
        if charge is None:
            if row:
                soft_delete(session, row)
            continue
        if not row:
            row = DeliveryCharge(organization_id=organization_id, district=district, charge=charge)
        row.charge = charge
        session.add(row)
    session.commit()
    return get_delivery_charges(session, organization_id)


def _charge_rows(session: Session, organization_id: int) -> Dict[str, DeliveryCharge]:
    statement = select_active(DeliveryCharge).where(
        DeliveryCharge.organization_id == organization_id
    )
    return {row.district: row for row in session.exec(statement).all()}


def _charge_for(session: Session, organization_id: int, district: str) -> Decimal:
    rows = _charge_rows(session, organization_id)
    row = rows.get(district) or rows.get(DEFAULT_DISTRICT)
    if not row:
        raise HTTPException(status_code=400, detail=f"Set a delivery charge for {district} first")
    return row.charge


def _items(session: Session, order_ids: List[int]):
    return session.exec(
        select_active(OrderItem).where(OrderItem.order_id.in_(order_ids)).order_by(OrderItem.id)
    ).all()


def payments_of(session: Session, order_ids: List[int]):
    return session.exec(
        select_active(Payment).where(Payment.order_id.in_(order_ids)).order_by(Payment.id)
    ).all()


def _payment_summary(total: Decimal, payments: list, session: Session) -> dict:
    paid = sum((p.amount for p in payments if p.status == APPROVED), Decimal("0.00"))
    pending = sum((p.amount for p in payments if p.status == PENDING), Decimal("0.00"))
    status = "paid" if paid >= total else "partial" if paid else "unpaid"
    return {
        "paid": paid,
        "pending": pending,
        "due": total - paid,
        "payment_status": status,
        "payments": [
            {
                **p.model_dump(),
                "method_uuid": session.get(PaymentMethod, p.method_id).uuid,
                "created_by": session.get(User, p.created_by).name,
                "reviewed_by": session.get(User, p.reviewed_by).name if p.reviewed_by else None,
            }
            for p in payments
        ],
    }


def _with_relations(session: Session, orders: List[Order]) -> List[dict]:
    items = _items(session, [o.id for o in orders])
    payments = payments_of(session, [o.id for o in orders])
    return [
        {
            **o.model_dump(),
            **_payment_summary(o.total, [p for p in payments if p.order_id == o.id], session),
            "created_by": session.get(User, o.created_by).name,
            "by_ai": session.get(User, o.created_by).is_bot,  # placed by the Messenger AI agent
            "next_statuses": NEXT_STATUSES[o.status],
            "items": [
                {**i.model_dump(), "line_total": i.unit_price * i.quantity}
                for i in items
                if i.order_id == o.id
            ],
        }
        for o in orders
    ]


def _words(status: str) -> str:
    return status.replace("_", " ")
