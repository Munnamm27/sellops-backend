from typing import Optional

from sqlalchemy import Index, Text, text
from sqlmodel import Field

from core.base_model import BaseTable


class BotPrompt(BaseTable, table=True):
    """A system prompt of the AI agent. Rows without an organization are the defaults every shop starts with;
    a shop's own row for the same key replaces the default for that shop."""

    __tablename__ = "bot_prompts"
    __table_args__ = (
        Index(
            "uq_bot_prompts_org_key",
            "organization_id",
            "key",
            unique=True,
            postgresql_where=text("deleted_at IS NULL AND organization_id IS NOT NULL"),
        ),
        Index("uq_bot_prompts_default_key", "key", unique=True, postgresql_where=text("deleted_at IS NULL AND organization_id IS NULL")),
    )

    organization_id: Optional[int] = Field(default=None, foreign_key="organizations.id", index=True)
    key: str  # which step of the agent uses it, like "products.answer"
    text: str = Field(sa_type=Text)
