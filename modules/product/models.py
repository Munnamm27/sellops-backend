from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, Column, Index
from sqlmodel import Field

from core.base_model import BaseTable, unique_active
from core.embeddings import DIMENSIONS


class Product(BaseTable, table=True):
    __tablename__ = "products"

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    category_id: Optional[int] = Field(default=None, foreign_key="categories.id", index=True)
    subcategory_id: Optional[int] = Field(default=None, foreign_key="subcategories.id", index=True)
    name: str
    description: Optional[str] = None
    image: Optional[str] = None  # file name in the bucket: <uuid>.png
    is_active: bool = True


class ProductVariant(BaseTable, table=True):
    """What is actually sold and counted. Every product has at least one."""

    __tablename__ = "product_variants"
    __table_args__ = (
        unique_active("uq_variants_product_name_active", "product_id", "name"),
        unique_active("uq_variants_org_sku_active", "organization_id", "sku"),
        CheckConstraint("price >= 0", name="ck_variants_price"),
        CheckConstraint("cost_price >= 0", name="ck_variants_cost_price"),
        CheckConstraint("discount_percent BETWEEN 0 AND 100", name="ck_variants_discount"),
        CheckConstraint("stock_quantity >= 0", name="ck_variants_stock"),
        CheckConstraint(
            "reserved_quantity >= 0 AND reserved_quantity <= stock_quantity",
            name="ck_variants_reserved",
        ),
        CheckConstraint("low_stock_threshold >= 0", name="ck_variants_threshold"),
    )

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    product_id: int = Field(foreign_key="products.id", index=True)
    name: str
    sku: Optional[str] = None
    price: Decimal = Field(max_digits=12, decimal_places=2)
    discount_percent: Decimal = Field(default=Decimal(0), max_digits=5, decimal_places=2)
    cost_price: Optional[Decimal] = Field(default=None, max_digits=12, decimal_places=2)
    stock_quantity: int = 0  # on the shelf; change it only through modules.stock
    reserved_quantity: int = 0  # promised to orders not yet shipped
    low_stock_threshold: int = 5

    @property
    def discounted_price(self) -> Decimal:
        discounted = self.price * (100 - self.discount_percent) / 100
        return discounted.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class ProductImageEmbedding(BaseTable, table=True):
    """CLIP embeddings of a product's current image, one per view (whole, zoomed, top);
    replaced when the image changes."""

    __tablename__ = "product_image_embeddings"
    __table_args__ = (
        unique_active("uq_product_image_embeddings_product_view_active", "product_id", "view"),
        Index(
            "ix_product_image_embeddings_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    product_id: int = Field(foreign_key="products.id", index=True)
    image: str  # the file it was made from
    view: str = "full"  # a key of embeddings.CATALOG_VIEWS
    model: str
    embedding: Any = Field(sa_column=Column(Vector(DIMENSIONS), nullable=False))
