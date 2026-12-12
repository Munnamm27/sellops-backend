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
    # stock is not here: it changes through /stock/movements, which keeps a history


class ProductCreate(BaseModel):
    name: Name
    description: Text = None
    is_active: bool = True
    category_uuid: Optional[str] = None
    subcategory_uuid: Optional[str] = None
    variants: List[VariantCreate] = Field(min_length=1, max_length=100)


class ProductUpdate(BaseModel):
    name: Name = None
    description: Text = None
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
    discounted_price: Decimal
    cost_price: Optional[Decimal]
    stock_quantity: int
    reserved_quantity: int


class ProductRead(BaseModel):
    uuid: str
    name: str
    description: Optional[str]
    image: Optional[str]  # stored file name
    image_url: Optional[str]  # temporary link to display it
    is_active: bool
    category: Optional[NamedRef]
    subcategory: Optional[NamedRef]
    variants: List[VariantRead]
    created_at: datetime
    updated_at: datetime


class ProductMatch(BaseModel):
    product: ProductRead
    # cosine similarity, 1 = identical. The scales differ: photo to photo, the same product scores
    # about 0.9 and others 0.6-0.7; words to photo, the right product scores only about 0.2-0.3
    similarity: float


class ProductPage(BaseModel):
    items: List[ProductRead]
    meta: PageMeta
