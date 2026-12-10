from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy import DateTime, Index, text
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BaseTable(SQLModel):
    """Columns every table has. Rows are never deleted, only marked with deleted_at."""

    id: Optional[int] = Field(default=None, primary_key=True)
    uuid: str = Field(default_factory=lambda: str(uuid4()), unique=True, index=True)

    created_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_type=DateTime(timezone=True),
        sa_column_kwargs={"onupdate": utcnow},
    )
    deleted_at: Optional[datetime] = Field(default=None, sa_type=DateTime(timezone=True))


def unique_active(name: str, *columns: str) -> Index:
    """Unique only among rows that are not soft-deleted."""
    return Index(name, *columns, unique=True, postgresql_where=text("deleted_at IS NULL"))
