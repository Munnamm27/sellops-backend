from sqlalchemy import func
from sqlmodel import Session, select


def paginate(session: Session, statement, page: int, limit: int) -> dict:
    total = session.exec(select(func.count()).select_from(statement.subquery())).one()
    items = session.exec(statement.offset((page - 1) * limit).limit(limit)).all()
    return {
        "items": items,
        "meta": {
            "totalItems": total,
            "itemCount": len(items),
            "itemsPerPage": limit,
            "totalPages": max((total + limit - 1) // limit, 1),
            "currentPage": page,
        },
    }
