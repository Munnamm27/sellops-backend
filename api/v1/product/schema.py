from datetime import datetime
from decimal import Decimal
from typing import Annotated, List, Optional

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from api.v1.common import Name, NamedRef, PageMeta, Text

Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Percent = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]
Stock = Annotated[int, Field(ge=0, le=1_000_000_000)]
Sku = Annotated[
    Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)]],
    AfterValidator(lambda value: value or None),  # "" would collide as a duplicate SKU
]
# only web addresses: the frontend puts this straight into an <img>
ImageUrl = Optional[Annotated[str, StringConstraints(pattern=r"^https?://\S+$", max_length=500)]]


class VariantCreate(BaseModel):
    name: Name = "Default"
    sku: Sku = None
    price: Money
    discount_percent: Percent = Decimal(0)
    cost_price: Optional[Money] = None
    stock_quantity: Stock = 0


class VariantUpdate(BaseModel):
    # send only what changes; null is accepted only where the value is optional
    name: Name = None
    sku: Sku = None
    price: Money = None
    discount_percent: Percent = None
    cost_price: Optional[Money] = None
    stock_quantity: Stock = None


class ProductCreate(BaseModel):
    name: Name
    description: Text = None
    image_url: ImageUrl = None
    is_active: bool = True
    category_uuid: Optional[str] = None
    subcategory_uuid: Optional[str] = None
    variants: List[VariantCreate] = Field(min_length=1, max_length=100)


class ProductUpdate(BaseModel):
    name: Name = None
    description: Text = None
    image_url: ImageUrl = None
    is_active: bool = None
    category_uuid: Optional[str] = None
    subcategory_uuid: Optional[str] = None


class VariantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uuid: str
    name: str
    sku: Optional[str]
    price: Decimal
    discount_percent: Decimal
    final_price: Decimal
    cost_price: Optional[Decimal]
    stock_quantity: int


class ProductRead(BaseModel):
    uuid: str
    name: str
    description: Optional[str]
    image_url: Optional[str]
    is_active: bool
    category: Optional[NamedRef]
    subcategory: Optional[NamedRef]
    variants: List[VariantRead]
    created_at: datetime
    updated_at: datetime


class ProductPage(BaseModel):
    items: List[ProductRead]
    meta: PageMeta
