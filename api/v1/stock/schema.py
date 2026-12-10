from datetime import datetime
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints, model_validator

from api.v1.common import PageMeta

Quantity = Annotated[int, Field(ge=0, le=1_000_000_000)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class MovementCreate(BaseModel):
    variant_uuid: str
    type: Literal["restock", "damage", "adjustment"]
    # restock/damage: how many arrived or broke. adjustment: the number actually counted
    quantity: Quantity
    note: Optional[Note] = None

    @model_validator(mode="after")
    def check(self):
        if self.type != "adjustment" and self.quantity == 0:
            raise ValueError("Quantity must be at least 1")
        if self.type != "restock" and not self.note:
            raise ValueError("Give a reason")
        return self


class ThresholdUpdate(BaseModel):
    low_stock_threshold: Quantity


class StockItem(BaseModel):
    uuid: str  # of the variant
    name: str
    sku: Optional[str]
    product_uuid: str
    product_name: str
    image_url: Optional[str]
    stock_quantity: int
    reserved_quantity: int
    available: int
    low_stock_threshold: int
    is_low: bool


class StockPage(BaseModel):
    items: List[StockItem]
    meta: PageMeta


class MovementRead(BaseModel):
    uuid: str
    product_name: str
    variant_name: str
    type: str
    quantity: int
    balance_after: int
    note: Optional[str]
    created_by: Optional[str]
    created_at: datetime


class MovementPage(BaseModel):
    items: List[MovementRead]
    meta: PageMeta
