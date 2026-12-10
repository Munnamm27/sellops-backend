from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

import modules.stock.crud as crud
from api.v1.stock.schema import (
    MovementCreate,
    MovementPage,
    StockItem,
    StockPage,
    ThresholdUpdate,
)
from core.database import get_session
from modules.auth.dependencies import require_permission
from modules.user.models import User

stock_router = APIRouter(prefix="/stock", tags=["Stock"])


@stock_router.get("", response_model=StockPage)
def read_stock(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    search: Optional[str] = Query(None, max_length=100),
    low_only: bool = False,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("stock.view")),
):
    return crud.list_stock(session, current_user.organization_id, page, limit, search, low_only)


@stock_router.get("/movements", response_model=MovementPage)
def read_movements(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    variant_uuid: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("stock.view")),
):
    return crud.list_movements(session, current_user.organization_id, page, limit, variant_uuid)


@stock_router.post("/movements", response_model=StockItem, status_code=201)
def create_movement(
    data: MovementCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("stock.adjust")),
):
    return crud.adjust_stock(session=session, actor=current_user, **data.model_dump())


@stock_router.patch("/{variant_uuid}", response_model=StockItem)
def update_threshold(
    variant_uuid: str,
    data: ThresholdUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("stock.adjust")),
):
    return crud.set_low_stock_threshold(
        session, current_user.organization_id, variant_uuid, data.low_stock_threshold
    )
