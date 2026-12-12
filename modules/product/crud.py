"""Every write is one transaction: all checks and changes, then a single commit.

Changes to a product or its variants first lock the product row, so two requests cannot
(for example) each delete one of the last two variants.
"""

from typing import List, Optional

from fastapi import HTTPException
from sqlmodel import Session, func, select

from core import embeddings, storage
from core.database import engine
from core.pagination import paginate
from core.soft_delete import select_active, soft_delete
from modules.category import crud as category_crud
from modules.category.models import Category, Subcategory
from modules.product.models import Product, ProductImageEmbedding, ProductVariant
from modules.stock import crud as stock_crud
from modules.stock.models import OPENING


def get_product(session: Session, product_uuid: str, organization_id: int, lock: bool = False) -> Product:
    statement = select_active(Product).where(
        Product.uuid == product_uuid, Product.organization_id == organization_id
    )
    if lock:
        statement = statement.with_for_update()
    product = session.exec(statement).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


def product_details(session: Session, product: Product) -> dict:
    return _with_relations(session, [product])[0]


def list_products(
    session: Session,
    organization_id: int,
    page: int,
    limit: int,
    search: Optional[str] = None,
    category_uuid: Optional[str] = None,
    subcategory_uuid: Optional[str] = None,
) -> dict:
    statement = select_active(Product).where(Product.organization_id == organization_id)
    # every word, in any order: "Anker earbuds" finds "Anker Soundcore R50i Earbuds"
    for word in (search or "").split():
        statement = statement.where(Product.name.icontains(word, autoescape=True))
    if category_uuid:
        category = category_crud.get_category(session, category_uuid, organization_id)
        statement = statement.where(Product.category_id == category.id)
    if subcategory_uuid:
        subcategory = category_crud.get_subcategory(session, subcategory_uuid, organization_id)
        statement = statement.where(Product.subcategory_id == subcategory.id)

    result = paginate(session, statement.order_by(Product.id.desc()), page, limit)
    result["items"] = _with_relations(session, result["items"])
    return result


def search_by_image(session: Session, organization_id: int, data: bytes, limit: int) -> List[dict]:
    # same checks as an upload: size, real image, pixel count
    views = embeddings.photo_views(storage.to_png(data))
    return _nearest(session, organization_id, embeddings.embed_images(views), limit)


def search_by_text(session: Session, organization_id: int, text: str, limit: int) -> List[dict]:
    return _nearest(session, organization_id, [embeddings.embed_text(text)], limit)


def _nearest(session: Session, organization_id: int, vectors: list, limit: int) -> List[dict]:
    """Products on sale whose photo is closest to any of the vectors, best first.
    Each product scores its best pair of (stored view, query vector)."""
    vectors = [vector for vector in vectors if vector is not None]
    if not vectors:
        raise HTTPException(status_code=503, detail="Product search by picture is not available right now")
    # shortcut: LEAST/MIN skips the HNSW index (full scan); fine for shop-sized catalogs, revisit past ~50k images
    distance = func.min(func.least(*(ProductImageEmbedding.embedding.cosine_distance(v) for v in vectors)))
    rows = session.exec(
        select(Product, distance)
        .join(ProductImageEmbedding, ProductImageEmbedding.product_id == Product.id)
        .where(
            Product.organization_id == organization_id,
            Product.is_active,
            Product.deleted_at.is_(None),
            ProductImageEmbedding.deleted_at.is_(None),
        )
        .group_by(Product.id)
        .order_by(distance)
        .limit(limit)
    ).all()
    products = _with_relations(session, [product for product, _ in rows])
    return [
        {"product": product, "similarity": round(1 - float(d), 4)}
        for product, (_, d) in zip(products, rows)
    ]


def create_product(
    session: Session,
    organization_id: int,
    user_id: int,
    variants: List[dict],
    category_uuid: Optional[str] = None,
    subcategory_uuid: Optional[str] = None,
    **fields,
) -> dict:
    """The product and all its variants are saved together, or nothing is."""
    category_id, subcategory_id = _place(session, organization_id, category_uuid, subcategory_uuid)
    product = Product(
        organization_id=organization_id,
        category_id=category_id,
        subcategory_id=subcategory_id,
        **fields,
    )
    session.add(product)
    session.flush()
    for variant in variants:
        _add_variant(session, product, variant, user_id)
    session.commit()
    session.refresh(product)
    return product_details(session, product)


def update_product(session: Session, organization_id: int, product_uuid: str, changes: dict) -> dict:
    product = get_product(session, product_uuid, organization_id, lock=True)

    if "category_uuid" in changes or "subcategory_uuid" in changes:
        current = product_details(session, product)
        old_category = current["category"].uuid if current["category"] else None
        old_subcategory = current["subcategory"].uuid if current["subcategory"] else None

        category_uuid = changes.get("category_uuid", old_category)
        if "subcategory_uuid" in changes:
            subcategory_uuid = changes["subcategory_uuid"]
            # a new subcategory on its own brings its category with it
            if subcategory_uuid and "category_uuid" not in changes:
                category_uuid = None
        else:
            # moving to another category drops the old subcategory
            subcategory_uuid = old_subcategory if category_uuid == old_category else None
        changes.pop("category_uuid", None)
        changes.pop("subcategory_uuid", None)

        product.category_id, product.subcategory_id = _place(
            session, organization_id, category_uuid, subcategory_uuid
        )

    product.sqlmodel_update(changes)
    session.add(product)
    session.commit()
    session.refresh(product)
    return product_details(session, product)


def set_image(session: Session, organization_id: int, product_uuid: str, data: bytes) -> dict:
    get_product(session, product_uuid, organization_id)  # fail before uploading anything
    name = storage.upload_image(data)  # outside the lock: the network can be slow
    product = get_product(session, product_uuid, organization_id, lock=True)
    product.image = name
    _drop_embedding(session, product.id)
    session.add(product)
    session.commit()
    session.refresh(product)
    return product_details(session, product)


def remove_image(session: Session, organization_id: int, product_uuid: str) -> dict:
    """The file stays in the bucket, like soft-deleted rows stay in the database."""
    product = get_product(session, product_uuid, organization_id, lock=True)
    product.image = None
    _drop_embedding(session, product.id)
    session.add(product)
    session.commit()
    session.refresh(product)
    return product_details(session, product)


def save_embedding(product_id: int, image: str, data: bytes) -> bool:
    """Runs after the upload response, in its own session.
    Skipped if the image changed meanwhile; all views or none, so a rerun of the backfill finds it."""
    views = embeddings.catalog_views(storage.to_png(data))
    vectors = embeddings.embed_images(list(views.values()))
    if any(vector is None for vector in vectors):
        return False
    with Session(engine) as session:
        statement = select(Product).where(Product.id == product_id).with_for_update()
        product = session.exec(statement).first()
        if not product or product.deleted_at or product.image != image:
            return False
        _drop_embedding(session, product.id)
        for view, vector in zip(views, vectors):
            session.add(
                ProductImageEmbedding(
                    organization_id=product.organization_id,
                    product_id=product.id,
                    image=image,
                    view=view,
                    model=embeddings.MODEL,
                    embedding=vector,
                )
            )
        session.commit()
        return True


def _drop_embedding(session: Session, product_id: int) -> None:
    statement = select_active(ProductImageEmbedding).where(
        ProductImageEmbedding.product_id == product_id
    )
    for row in session.exec(statement).all():
        soft_delete(session, row)


def delete_product(session: Session, organization_id: int, product_uuid: str) -> dict:
    product = get_product(session, product_uuid, organization_id, lock=True)
    variants = _variants(session, [product.id], lock=True)
    _ensure_not_reserved(variants)
    for variant in variants:
        soft_delete(session, variant)
    _drop_embedding(session, product.id)
    soft_delete(session, product)
    session.commit()
    return {"message": "Product deleted"}


def create_variant(
    session: Session, organization_id: int, user_id: int, product_uuid: str, data: dict
) -> dict:
    product = get_product(session, product_uuid, organization_id, lock=True)
    _add_variant(session, product, data, user_id)
    session.commit()
    return product_details(session, product)


def update_variant(
    session: Session, organization_id: int, product_uuid: str, variant_uuid: str, changes: dict
) -> dict:
    product = get_product(session, product_uuid, organization_id, lock=True)
    variant = _get_variant(session, product, variant_uuid)
    if changes.get("name", variant.name) != variant.name:
        _ensure_variant_name_free(session, product.id, changes["name"])
    if changes.get("sku") and changes["sku"] != variant.sku:
        _ensure_sku_free(session, organization_id, changes["sku"])
    variant.sqlmodel_update(changes)
    session.add(variant)
    session.commit()
    return product_details(session, product)


def delete_variant(
    session: Session, organization_id: int, product_uuid: str, variant_uuid: str
) -> dict:
    product = get_product(session, product_uuid, organization_id, lock=True)
    variant = _get_variant(session, product, variant_uuid)
    if len(_variants(session, [product.id])) == 1:
        raise HTTPException(status_code=400, detail="A product needs at least one variant")
    session.refresh(variant, with_for_update=True)  # an order may be reserving it right now
    _ensure_not_reserved([variant])
    soft_delete(session, variant)
    session.commit()
    return product_details(session, product)


def _place(
    session: Session,
    organization_id: int,
    category_uuid: Optional[str],
    subcategory_uuid: Optional[str],
):
    """Returns (category_id, subcategory_id), share-locked until the caller commits."""
    category = subcategory = None
    if category_uuid:
        category = category_crud.get_category(
            session, category_uuid, organization_id, category_crud.SHARE
        )
    if subcategory_uuid:
        subcategory = category_crud.get_subcategory(
            session, subcategory_uuid, organization_id, category_crud.SHARE
        )
        if category and subcategory.category_id != category.id:
            raise HTTPException(status_code=422, detail="Subcategory is not in this category")
        return subcategory.category_id, subcategory.id
    return (category.id if category else None), None


def _variants(session: Session, product_ids: List[int], lock: bool = False):
    statement = (
        select_active(ProductVariant)
        .where(ProductVariant.product_id.in_(product_ids))
        .order_by(ProductVariant.id)
    )
    if lock:
        statement = statement.with_for_update()
    return session.exec(statement).all()


def _ensure_not_reserved(variants) -> None:
    if any(v.reserved_quantity for v in variants):
        raise HTTPException(status_code=400, detail="Open orders are waiting for this item")


def _get_variant(session: Session, product: Product, variant_uuid: str) -> ProductVariant:
    variant = session.exec(
        select_active(ProductVariant).where(
            ProductVariant.uuid == variant_uuid, ProductVariant.product_id == product.id
        )
    ).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Variant not found")
    return variant


def _add_variant(session: Session, product: Product, data: dict, user_id: int) -> None:
    """Does not commit."""
    _ensure_variant_name_free(session, product.id, data["name"])
    if data.get("sku"):
        _ensure_sku_free(session, product.organization_id, data["sku"])
    opening = data.pop("stock_quantity", 0)
    variant = ProductVariant(
        organization_id=product.organization_id, product_id=product.id, **data
    )
    session.add(variant)
    session.flush()
    if opening:
        stock_crud.record_movement(session, variant, OPENING, opening, user_id)
        session.flush()


def _ensure_variant_name_free(session: Session, product_id: int, name: str) -> None:
    statement = select_active(ProductVariant).where(
        ProductVariant.product_id == product_id, ProductVariant.name == name
    )
    if session.exec(statement).first():
        raise HTTPException(status_code=409, detail=f"This product already has a variant '{name}'")


def _ensure_sku_free(session: Session, organization_id: int, sku: str) -> None:
    statement = select_active(ProductVariant).where(
        ProductVariant.organization_id == organization_id, ProductVariant.sku == sku
    )
    if session.exec(statement).first():
        raise HTTPException(status_code=409, detail=f"SKU '{sku}' is already used")


def _with_relations(session: Session, products: List[Product]) -> List[dict]:
    variants = _variants(session, [p.id for p in products])
    return [
        {
            **p.model_dump(),
            "image_url": storage.image_url(p.image),
            "category": session.get(Category, p.category_id) if p.category_id else None,
            "subcategory": session.get(Subcategory, p.subcategory_id) if p.subcategory_id else None,
            "variants": [v for v in variants if v.product_id == p.id],
        }
        for p in products
    ]
