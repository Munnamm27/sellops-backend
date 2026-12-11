from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Index, text
from sqlmodel import Field

from core.base_model import BaseTable


class Handoff(BaseTable, table=True):
    """A Messenger chat the AI agent passed to a person. No longer used: the agent always replies now.
    Kept so the rows already saved stay (we never hard delete)."""

    __tablename__ = "handoffs"
    __table_args__ = (
        # one open handoff per customer per page
        Index(
            "uq_handoffs_open",
            "facebook_page_id",
            "sender_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL AND resolved_at IS NULL"),
        ),
    )

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    facebook_page_id: int = Field(foreign_key="facebook_pages.id", index=True)
    sender_id: str = Field(index=True)  # the customer's Messenger id for this page
    reason: str
    last_message: Optional[str] = None
    resolved_at: Optional[datetime] = Field(default=None, sa_type=DateTime(timezone=True))
    resolved_by: Optional[int] = Field(default=None, foreign_key="users.id")
