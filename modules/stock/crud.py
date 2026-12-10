"""Stock only changes through record_movement, with the variant row locked until commit."""

from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session, or_

from core import storage
from core.pagination import paginate
from core.soft_delete import select_active
from modules.product.models import Product, ProductVariant
from modules.stock.models import ADJUSTMENT, DAMAGE, StockMovement
from modules.user.models import User


def record_movement(
    session: Session,
    variant: ProductVariant,
    type: str,
    quantity: int,
    user_id: Optional[int],
    note: Optional[str] = None,
    order_id: Optional[int] = None,
) -> StockMovement:
    """Writes the history row for a change already allowed. Does not commit.

    The caller must hold the variant row (locked, or just inserted).
    """
    balance = variant.stock_quantity + quantity
    if balance < variant.reserved_quantity:
        detail = f"Only {variant.stock_quantity - variant.reserved_quantity} available"
        if variant.reserved_quantity:
            detail += f" ({variant.reserved_quantity} reserved for orders)"
        raise HTTPException(status_code=400, detail=detail)
    variant.stock_quantity = balance
    movement = StockMovement(
        organization_id=variant.organization_id,
        variant_id=variant.id,
        type=type,
        quantity=quantity,
        balance_after=balance,
        note=note,
        order_id=order_id,
        created_by=user_id,
    )
    session.add(variant)
    session.add(movement)
    return movement


def adjust_stock(
    session: Session, actor: User, variant_uuid: str, type: str, quantity: int, note: Optional[str]
) -> dict:
    """quantity is how many arrived or broke; for a correction it is the number counted."""
    variant = _get_variant(session, variant_uuid, actor.organization_id, lock=True)
    if type == ADJUSTMENT:
        change = quantity - variant.stock_quantity
        if change == 0:
            raise HTTPException(status_code=400, detail=f"Stock is already {quantity}")
    else:
        change = -quantity if type == DAMAGE else quantity
    record_movement(session, variant, type, change, actor.id, note)
    session.commit()
    return stock_item(session, variant)


def set_low_stock_threshold(
    session: Session, organization_id: int, variant_uuid: str, threshold: int
) -> dict:
    variant = _get_variant(session, variant_uuid, organization_id, lock=True)
    variant.low_stock_threshold = threshold
    session.add(variant)
    session.commit()
    return stock_item(session, variant)


def stock_item(session: Session, variant: ProductVariant) -> dict:
    product = session.get(Product, variant.product_id)
    available = variant.stock_quantity - variant.reserved_quantity
    return {
        **variant.model_dump(),
        "product_uuid": product.uuid,
        "product_name": product.name,
        "image_url": storage.image_url(product.image),
        "available": available,
        "is_low": available <= variant.low_stock_threshold,
    }


def list_stock(
    session: Session,
    organization_id: int,
    page: int,
    limit: int,
    search: Optional[str] = None,
    low_only: bool = False,
) -> dict:
    statement = (
        select_active(ProductVariant)
        .join(Product, Product.id == ProductVariant.product_id)
        .where(ProductVariant.organization_id == organization_id, Product.deleted_at.is_(None))
    )
    if search:
        statement = statement.where(
            or_(
                Product.name.icontains(search, autoescape=True),
                ProductVariant.sku.icontains(search, autoescape=True),
            )
        )
    if low_only:
        statement = statement.where(
            ProductVariant.stock_quantity - ProductVariant.reserved_quantity
            <= ProductVariant.low_stock_threshold
        )
    result = paginate(session, statement.order_by(Product.name, ProductVariant.id), page, limit)
    result["items"] = [stock_item(session, v) for v in result["items"]]
    return result


def list_movements(
    session: Session,
    organization_id: int,
    page: int,
    limit: int,
    variant_uuid: Optional[str] = None,
) -> dict:
    statement = select_active(StockMovement).where(StockMovement.organization_id == organization_id)
    if variant_uuid:
        variant = _get_variant(session, variant_uuid, organization_id)
        statement = statement.where(StockMovement.variant_id == variant.id)
    result = paginate(session, statement.order_by(StockMovement.id.desc()), page, limit)
    result["items"] = [_movement_details(session, m) for m in result["items"]]
    return result


def _movement_details(session: Session, movement: StockMovement) -> dict:
    # deleted products and users still appear in the history
    variant = session.get(ProductVariant, movement.variant_id)
    user = session.get(User, movement.created_by) if movement.created_by else None
    return {
        **movement.model_dump(),
        "variant_name": variant.name,
        "product_name": session.get(Product, variant.product_id).name,
        "created_by": user.name if user else None,
    }


def _get_variant(
    session: Session, variant_uuid: str, organization_id: int, lock: bool = False
) -> ProductVariant:
    statement = select_active(ProductVariant).where(
        ProductVariant.uuid == variant_uuid, ProductVariant.organization_id == organization_id
    )
    if lock:
        statement = statement.with_for_update()
    variant = session.exec(statement).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Item not found")
    return variant
