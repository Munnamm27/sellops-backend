"""order lookup prompt mentions the estimated delivery date

Revision ID: dba7706c073d
Revises: 3a2d425c01ba
Create Date: 2026-12-12 08:34:25.844364

"""
from typing import Sequence, Union

from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = 'dba7706c073d'
down_revision: Union[str, Sequence[str], None] = '3a2d425c01ba'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


BEFORE = "- If a phone number or order number is required, politely ask for it."
LINE = "- For an order not yet delivered or cancelled, mention its estimated delivery date (`estimated_delivery`), written like 14 December 2026.\n"


def _replace(before, after):
    # the default, and any shop's own copy that still has the line it goes before
    op.execute(
        sa.text("UPDATE bot_prompts SET text = replace(text, :before, :after), updated_at = :now "
                "WHERE key = 'orders.answer' AND deleted_at IS NULL AND position(:before in text) > 0")
        .bindparams(before=before, after=after, now=datetime.now(timezone.utc))
    )


def upgrade() -> None:
    """Upgrade schema."""
    _replace(BEFORE, LINE + BEFORE)


def downgrade() -> None:
    """Downgrade schema."""
    _replace(LINE + BEFORE, BEFORE)
