from decimal import Decimal
from typing import Optional

from sqlalchemy import CheckConstraint
from sqlmodel import Field

from core.base_model import BaseTable, unique_active


class PaymentMethod(BaseTable, table=True):
    __tablename__ = "payment_methods"
    __table_args__ = (unique_active("uq_payment_methods_name_active", "organization_id", "name"),)

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    name: str
    requires_transaction_id: bool = False
    requires_phone: bool = False
    is_active: bool = True


class Payment(BaseTable, table=True):
    """Money received for an order. A wrong entry is soft-deleted, never edited."""

    __tablename__ = "payments"
    __table_args__ = (
        # one transfer cannot be counted twice
        unique_active("uq_payments_transaction_active", "method_id", "transaction_id"),
        CheckConstraint("amount > 0", name="ck_payments_amount"),
    )

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    order_id: int = Field(foreign_key="orders.id", index=True)
    method_id: int = Field(foreign_key="payment_methods.id", index=True)
    method_name: str  # copied, so renaming a method does not rewrite the past
    amount: Decimal = Field(max_digits=14, decimal_places=2)
    transaction_id: Optional[str] = None
    phone: Optional[str] = None
    note: Optional[str] = None
    created_by: int = Field(foreign_key="users.id")
