from sqlmodel import Session, select

from core.base_model import utcnow


def select_active(model):
    return select(model).where(model.deleted_at.is_(None))


def soft_delete(session: Session, row) -> None:
    row.deleted_at = utcnow()
    session.add(row)
