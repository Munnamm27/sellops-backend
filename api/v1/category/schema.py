from typing import List, Optional

from pydantic import BaseModel, ConfigDict

from api.v1.common import Name, NamedRef, Text


class CategoryCreate(BaseModel):
    name: Name
    description: Text = None


class SubcategoryCreate(CategoryCreate):
    category_uuid: str


class CategoryUpdate(BaseModel):
    # send only what changes; name cannot be null
    name: Name = None
    description: Text = None


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uuid: str
    name: str
    description: Optional[str]
    subcategories: List["SubcategoryItem"]


class SubcategoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uuid: str
    name: str
    description: Optional[str]


class SubcategoryRead(SubcategoryItem):
    category: NamedRef
