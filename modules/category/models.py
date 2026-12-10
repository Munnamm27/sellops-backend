from typing import Optional

from sqlmodel import Field

from core.base_model import BaseTable, unique_active


class Category(BaseTable, table=True):
    __tablename__ = "categories"
    __table_args__ = (unique_active("uq_categories_org_name_active", "organization_id", "name"),)

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    name: str
    description: Optional[str] = None


class Subcategory(BaseTable, table=True):
    __tablename__ = "subcategories"
    __table_args__ = (unique_active("uq_subcategories_category_name_active", "category_id", "name"),)

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    category_id: int = Field(foreign_key="categories.id", index=True)
    name: str
    description: Optional[str] = None
