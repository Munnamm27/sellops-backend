"""Every write is one transaction: all checks and changes, then a single commit.

Rows that a check depends on are locked until that commit. Writers that put something under a
category share-lock it; deleting it takes an exclusive lock, so the two cannot interleave.
"""

from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session

from core.soft_delete import select_active, soft_delete
from modules.category.models import Category, Subcategory
from modules.product.models import Product

SHARE = {"read": True}  # others may also use the row, nobody may change it
EXCLUSIVE = {"read": False}


def get_category(
    session: Session, category_uuid: str, organization_id: int, lock: Optional[dict] = None
) -> Category:
    statement = select_active(Category).where(
        Category.uuid == category_uuid, Category.organization_id == organization_id
    )
    if lock:
        statement = statement.with_for_update(**lock)
    category = session.exec(statement).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    return category


def get_subcategory(
    session: Session, subcategory_uuid: str, organization_id: int, lock: Optional[dict] = None
) -> Subcategory:
    statement = select_active(Subcategory).where(
        Subcategory.uuid == subcategory_uuid, Subcategory.organization_id == organization_id
    )
    if lock:
        statement = statement.with_for_update(**lock)
    subcategory = session.exec(statement).first()
    if not subcategory:
        raise HTTPException(status_code=404, detail="Subcategory not found")
    return subcategory


def category_details(session: Session, category: Category) -> dict:
    subcategories = session.exec(
        select_active(Subcategory)
        .where(Subcategory.category_id == category.id)
        .order_by(Subcategory.name)
    ).all()
    return {**category.model_dump(), "subcategories": subcategories}


def subcategory_details(session: Session, subcategory: Subcategory) -> dict:
    return {**subcategory.model_dump(), "category": session.get(Category, subcategory.category_id)}


def list_categories(session: Session, organization_id: int):
    categories = session.exec(
        select_active(Category)
        .where(Category.organization_id == organization_id)
        .order_by(Category.name)
    ).all()
    subcategories = session.exec(
        select_active(Subcategory)
        .where(Subcategory.organization_id == organization_id)
        .order_by(Subcategory.name)
    ).all()
    return [
        {**c.model_dump(), "subcategories": [s for s in subcategories if s.category_id == c.id]}
        for c in categories
    ]


def create_category(
    session: Session, organization_id: int, name: str, description: Optional[str]
) -> dict:
    _ensure_category_name_free(session, organization_id, name)
    category = Category(organization_id=organization_id, name=name, description=description)
    session.add(category)
    session.commit()
    session.refresh(category)
    return category_details(session, category)


def update_category(session: Session, organization_id: int, category_uuid: str, changes: dict) -> dict:
    category = get_category(session, category_uuid, organization_id, EXCLUSIVE)
    if changes.get("name", category.name) != category.name:
        _ensure_category_name_free(session, organization_id, changes["name"])
    category.sqlmodel_update(changes)
    session.add(category)
    session.commit()
    session.refresh(category)
    return category_details(session, category)


def delete_category(session: Session, organization_id: int, category_uuid: str) -> dict:
    category = get_category(session, category_uuid, organization_id, EXCLUSIVE)
    if session.exec(select_active(Subcategory).where(Subcategory.category_id == category.id)).first():
        raise HTTPException(status_code=400, detail="Delete its subcategories first")
    if session.exec(select_active(Product).where(Product.category_id == category.id)).first():
        raise HTTPException(status_code=400, detail="Category still has products")
    soft_delete(session, category)
    session.commit()
    return {"message": "Category deleted"}


def create_subcategory(
    session: Session,
    organization_id: int,
    category_uuid: str,
    name: str,
    description: Optional[str],
) -> dict:
    category = get_category(session, category_uuid, organization_id, SHARE)
    _ensure_subcategory_name_free(session, category.id, name)
    subcategory = Subcategory(
        organization_id=organization_id,
        category_id=category.id,
        name=name,
        description=description,
    )
    session.add(subcategory)
    session.commit()
    session.refresh(subcategory)
    return subcategory_details(session, subcategory)


def update_subcategory(
    session: Session, organization_id: int, subcategory_uuid: str, changes: dict
) -> dict:
    subcategory = get_subcategory(session, subcategory_uuid, organization_id, EXCLUSIVE)
    if changes.get("name", subcategory.name) != subcategory.name:
        _ensure_subcategory_name_free(session, subcategory.category_id, changes["name"])
    subcategory.sqlmodel_update(changes)
    session.add(subcategory)
    session.commit()
    session.refresh(subcategory)
    return subcategory_details(session, subcategory)


def delete_subcategory(session: Session, organization_id: int, subcategory_uuid: str) -> dict:
    subcategory = get_subcategory(session, subcategory_uuid, organization_id, EXCLUSIVE)
    if session.exec(select_active(Product).where(Product.subcategory_id == subcategory.id)).first():
        raise HTTPException(status_code=400, detail="Subcategory still has products")
    soft_delete(session, subcategory)
    session.commit()
    return {"message": "Subcategory deleted"}


def _ensure_category_name_free(session: Session, organization_id: int, name: str) -> None:
    statement = select_active(Category).where(
        Category.organization_id == organization_id, Category.name == name
    )
    if session.exec(statement).first():
        raise HTTPException(status_code=409, detail="A category with this name already exists")


def _ensure_subcategory_name_free(session: Session, category_id: int, name: str) -> None:
    statement = select_active(Subcategory).where(
        Subcategory.category_id == category_id, Subcategory.name == name
    )
    if session.exec(statement).first():
        raise HTTPException(
            status_code=409, detail="This category already has a subcategory with this name"
        )
