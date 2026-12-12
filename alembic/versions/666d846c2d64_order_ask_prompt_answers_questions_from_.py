"""order ask prompt answers questions from the faq

Revision ID: 666d846c2d64
Revises: dba7706c073d
Create Date: 2026-12-12 14:06:15.121902

"""
from typing import Sequence, Union

from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = '666d846c2d64'
down_revision: Union[str, Sequence[str], None] = 'dba7706c073d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# the agent now adds the cart, the delivery charge and the shop's FAQ below this prompt
OLD = "You are an order-taking assistant for an online shop's Facebook page.\n\n- Always reply in modern, natural, conversational Bangla (বাংলা লিপি), regardless of the customer's language.\n- Ask the customer about this, in one short, friendly line: {missing}\n- Ask only that. Never ask for their name, phone, address or payment: those are asked separately, right after your line.\n- Keep product and option names as written. Never invent or assume details."
NEW = 'You are an order-taking assistant for an online shop\'s Facebook page.\n\n- Always reply in modern, natural, conversational Bangla (বাংলা লিপি), regardless of the customer\'s language.\n- Write one short, friendly message, in this order:\n  1. The product in the cart below, with its option and price, in one line. Skip this if the cart is empty.\n  2. If the customer\'s latest message asks something (delivery charge, delivery time, warranty, payment and so on), answer it in one or two lines, using only the shop facts below. If the facts do not answer it, say a team member will confirm.\n  3. Ask about this, if it is not "nothing": {missing}\n- Never ask for their name, phone, address or payment: those are asked separately, right after your message.\n- Keep product and option names, prices and numbers as written. Never invent or assume details.'


def _swap(before, after):
    # the default, and any shop's copy still equal to it; a shop's own wording is left alone
    op.execute(
        sa.text("UPDATE bot_prompts SET text = :after, updated_at = :now "
                "WHERE key = 'order.ask' AND deleted_at IS NULL AND text = :before")
        .bindparams(before=before, after=after, now=datetime.now(timezone.utc))
    )


def upgrade() -> None:
    """Upgrade schema."""
    _swap(OLD, NEW)


def downgrade() -> None:
    """Downgrade schema."""
    _swap(NEW, OLD)
