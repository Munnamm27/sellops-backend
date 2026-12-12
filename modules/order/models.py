from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import CheckConstraint
from sqlmodel import Field

from core.base_model import BaseTable, unique_active

PLACED = "placed"
CONFIRMED = "confirmed"
SEND_TO_DELIVERY = "send_to_delivery"
DELIVERED = "delivered"
CANCELLED = "cancelled"

# what an order in each status may become
NEXT_STATUSES = {
    PLACED: [CONFIRMED, CANCELLED],
    CONFIRMED: [SEND_TO_DELIVERY, CANCELLED],
    SEND_TO_DELIVERY: [DELIVERED, CANCELLED],
    DELIVERED: [],
    CANCELLED: [],
}

DEFAULT_DISTRICT = "default"  # the charge for districts without their own

# days from the order date to its estimated delivery
DELIVERY_DAYS_DHAKA = 3
DELIVERY_DAYS_OUTSIDE_DHAKA = 5

# how the customer chose to pay
COD = "cod"
PAY_NOW = "pay_now"


class Order(BaseTable, table=True):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("subtotal >= 0 AND delivery_charge >= 0", name="ck_orders_amounts"),
        CheckConstraint("total = subtotal + delivery_charge", name="ck_orders_total"),
        CheckConstraint("payment_mode IN ('cod', 'pay_now')", name="ck_orders_payment_mode"),
    )

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    customer_name: str
    customer_phone: str = Field(index=True)
    district: str
    thana: str
    address: str
    note: Optional[str] = None
    status: str = Field(default=PLACED, index=True)
    payment_mode: str = COD
    subtotal: Decimal = Field(max_digits=14, decimal_places=2)
    delivery_charge: Decimal = Field(max_digits=12, decimal_places=2)
    total: Decimal = Field(max_digits=14, decimal_places=2)
    estimated_delivery_date: date  # set when the order is placed, see estimated_delivery()
    created_by: int = Field(foreign_key="users.id")


class OrderItem(BaseTable, table=True):
    """Names and price are copied, so editing a product never changes past orders."""

    __tablename__ = "order_items"
    __table_args__ = (
        unique_active("uq_order_items_variant_active", "order_id", "variant_id"),
        CheckConstraint("quantity > 0", name="ck_order_items_quantity"),
        CheckConstraint("unit_price >= 0", name="ck_order_items_price"),
    )

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    order_id: int = Field(foreign_key="orders.id", index=True)
    variant_id: int = Field(foreign_key="product_variants.id", index=True)
    product_name: str
    variant_name: str
    unit_price: Decimal = Field(max_digits=12, decimal_places=2)
    quantity: int


class DeliveryCharge(BaseTable, table=True):
    __tablename__ = "delivery_charges"
    __table_args__ = (
        unique_active("uq_delivery_charges_district_active", "organization_id", "district"),
        CheckConstraint("charge >= 0", name="ck_delivery_charges_charge"),
    )

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    district: str
    charge: Decimal = Field(max_digits=12, decimal_places=2)
