from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query, UploadFile
from sqlmodel import Session

import modules.product.crud as crud
from api.v1.product.schema import (
    ProductMatch,
    ProductCreate,
    ProductPage,
    ProductRead,
    ProductUpdate,
    VariantCreate,
    VariantUpdate,
)
from core.database import get_session
from core.storage import MAX_BYTES
from modules.auth.dependencies import require_permission
from modules.user.models import User

product_router = APIRouter(prefix="/products", tags=["Products"])


@product_router.get("", response_model=ProductPage)
def read_products(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    search: Optional[str] = Query(None, max_length=100),
    category_uuid: Optional[str] = None,
    subcategory_uuid: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("product.view")),
):
    return crud.list_products(
        session,
        current_user.organization_id,
        page,
        limit,
        search,
        category_uuid,
        subcategory_uuid,
    )


@product_router.post("/search/image", response_model=List[ProductMatch])
def search_by_image(
    file: UploadFile,
    limit: int = Query(3, ge=1, le=10),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("product.view")),
):
    """Products whose photo looks like the uploaded one, e.g. a customer's Messenger photo."""
    data = file.file.read(MAX_BYTES + 1)
    return crud.search_by_image(session, current_user.organization_id, data, limit)


@product_router.get("/search/text", response_model=List[ProductMatch])
def search_by_text(
    q: str = Query(min_length=2, max_length=100),
    limit: int = Query(3, ge=1, le=10),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("product.view")),
):
    """Products whose photo matches a description, e.g. "red smart watch". Works best in English."""
    return crud.search_by_text(session, current_user.organization_id, q, limit)


@product_router.get("/{uuid}", response_model=ProductRead)
def read_product(
    uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("product.view")),
):
    product = crud.get_product(session, uuid, current_user.organization_id)
    return crud.product_details(session, product)


@product_router.post("", response_model=ProductRead, status_code=201)
def create_product(
    data: ProductCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("product.create")),
):
    return crud.create_product(
        session, current_user.organization_id, current_user.id, **data.model_dump()
    )


@product_router.patch("/{uuid}", response_model=ProductRead)
def update_product(
    uuid: str,
    data: ProductUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("product.update")),
):
    changes = data.model_dump(exclude_unset=True)
    return crud.update_product(session, current_user.organization_id, uuid, changes)


@product_router.delete("/{uuid}")
def delete_product(
    uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("product.delete")),
):
    return crud.delete_product(session, current_user.organization_id, uuid)


@product_router.put("/{uuid}/image", response_model=ProductRead)
def upload_image(
    uuid: str,
    file: UploadFile,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("product.update")),
):
    # one byte over the limit is enough to know it is too big
    data = file.file.read(MAX_BYTES + 1)
    product = crud.set_image(session, current_user.organization_id, uuid, data)
    # Replicate takes seconds, so the upload does not wait for it
    background_tasks.add_task(crud.save_embedding, product["id"], product["image"], data)
    return product


@product_router.delete("/{uuid}/image", response_model=ProductRead)
def remove_image(
    uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("product.update")),
):
    return crud.remove_image(session, current_user.organization_id, uuid)


@product_router.post("/{uuid}/variants", response_model=ProductRead, status_code=201)
def create_variant(
    uuid: str,
    data: VariantCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("product.update")),
):
    return crud.create_variant(
        session, current_user.organization_id, current_user.id, uuid, data.model_dump()
    )


@product_router.patch("/{uuid}/variants/{variant_uuid}", response_model=ProductRead)
def update_variant(
    uuid: str,
    variant_uuid: str,
    data: VariantUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("product.update")),
):
    changes = data.model_dump(exclude_unset=True)
    return crud.update_variant(
        session, current_user.organization_id, uuid, variant_uuid, changes
    )


@product_router.delete("/{uuid}/variants/{variant_uuid}", response_model=ProductRead)
def delete_variant(
    uuid: str,
    variant_uuid: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("product.update")),
):
    return crud.delete_variant(session, current_user.organization_id, uuid, variant_uuid)
