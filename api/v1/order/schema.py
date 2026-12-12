from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints, field_validator

from api.v1.common import PageMeta, Name, Phone, Text
from modules.order.districts import DISTRICTS
from modules.order.models import DEFAULT_DISTRICT

PaymentMode = Literal["cod", "pay_now"]
Status = Literal["placed", "confirmed", "send_to_delivery", "delivered", "cancelled"]
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
Charge = Annotated[Decimal, Field(ge=0, le=1_000_000, decimal_places=2)]


class OrderItemCreate(BaseModel):
    variant_uuid: str
    quantity: Annotated[int, Field(ge=1, le=10_000)]


class OrderCreate(BaseModel):
    customer_name: Name
    customer_phone: Phone
    district: str
    thana: Name
    address: Address
    note: Text = None
    payment_mode: PaymentMode = "cod"
    items: Annotated[List[OrderItemCreate], Field(min_length=1, max_length=50)]

    @field_validator("district")
    @classmethod
    def known_district(cls, value):
        if value not in DISTRICTS:
            raise ValueError("Unknown district")
        return value

    @field_validator("items")
    @classmethod
    def no_repeats(cls, items):
        if len({i.variant_uuid for i in items}) != len(items):
            raise ValueError("Each item can only be listed once")
        return items


class OrderItemRead(BaseModel):
    uuid: str
    product_name: str
    variant_name: str
    unit_price: Decimal
    quantity: int
    line_total: Decimal


class PaymentRead(BaseModel):
    uuid: str
    method_uuid: str
    method_name: str
    status: Literal["pending", "approved", "rejected"]
    reviewed_by: Optional[str]
    reviewed_at: Optional[datetime]
    amount: Decimal
    transaction_id: Optional[str]
    phone: Optional[str]
    note: Optional[str]
    created_by: str
    created_at: datetime


class OrderRead(BaseModel):
    uuid: str
    customer_name: str
    customer_phone: str
    district: str
    thana: str
    address: str
    note: Optional[str]
    status: Status
    next_statuses: List[Status]
    payment_mode: PaymentMode
    subtotal: Decimal
    delivery_charge: Decimal
    total: Decimal
    estimated_delivery_date: date
    items: List[OrderItemRead]
    paid: Decimal
    pending: Decimal  # recorded, waiting for approval
    due: Decimal
    payment_status: Literal["unpaid", "partial", "paid"]
    payments: List[PaymentRead]
    created_by: str
    by_ai: bool  # placed by the Messenger AI agent
    created_at: datetime


class OrderStats(BaseModel):
    orders: int  # placed in the period
    revenue: Decimal  # their totals, cancelled ones left out
    by_status: Dict[Status, int]  # where those orders are now


class OrderPage(BaseModel):
    items: List[OrderRead]
    meta: PageMeta


class DistrictCharge(BaseModel):
    district: str
    charge: Optional[Decimal]


class DeliveryCharges(BaseModel):
    default_charge: Optional[Decimal]
    districts: List[DistrictCharge]


class DeliveryChargesUpdate(BaseModel):
    # district name, or "default" -> charge; null removes it
    charges: Dict[str, Optional[Charge]]

    @field_validator("charges")
    @classmethod
    def known_districts(cls, charges):
        unknown = set(charges) - set(DISTRICTS) - {DEFAULT_DISTRICT}
        if unknown:
            raise ValueError(f"Unknown district: {', '.join(sorted(unknown))}")
        return charges
