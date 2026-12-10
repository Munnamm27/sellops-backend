from typing import Optional

from sqlalchemy import CheckConstraint
from sqlmodel import Field

from core.base_model import BaseTable

OPENING = "opening"
RESTOCK = "restock"
DAMAGE = "damage"
ADJUSTMENT = "adjustment"
# orders will add "sale" and "return"


class StockMovement(BaseTable, table=True):
    """One change to the stock of a variant. Never edited: a mistake gets a correcting row."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint("quantity <> 0", name="ck_movements_quantity"),
        CheckConstraint("balance_after >= 0", name="ck_movements_balance"),
    )

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    variant_id: int = Field(foreign_key="product_variants.id", index=True)
    type: str
    quantity: int  # the change: +50 or -2
    balance_after: int
    note: Optional[str] = None
    created_by: Optional[int] = Field(default=None, foreign_key="users.id")  # none: migrated stock
