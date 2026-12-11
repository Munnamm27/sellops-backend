"""remove handoff from the agent prompts

Revision ID: 73f2c1c13ba0
Revises: 678584e16084
Create Date: 2026-12-11 23:15:30.150363

"""
from typing import Sequence, Union

from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = '73f2c1c13ba0'
down_revision: Union[str, Sequence[str], None] = '678584e16084'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


HANDOFF_LINE = "- handoff: wants a human, complains, or asks for a refund\n"
# (before, after) for router.classify: the default and every shop's own copy that still has the same wording
ROUTER = [
    (HANDOFF_LINE, ""),
    ("opening hours\n- small_talk", "opening hours, or wants a refund or to return a product\n- small_talk"),
    ("- small_talk: greetings, thanks, or anything else", "- small_talk: greetings, thanks, wants to talk to a person, complains, or anything else"),
]
REPLY_OLD = "Never make them up; say a team member will confirm."
REPLY_NEW = REPLY_OLD + "\nIf they want to talk to a person or complain, be kind and say the team will see this chat and reply here."


def _replace(key, before, after, defaults_only=False):
    where = "key = :key AND deleted_at IS NULL" + (" AND organization_id IS NULL" if defaults_only else "")
    op.execute(
        sa.text(f"UPDATE bot_prompts SET text = replace(text, :before, :after), updated_at = :now WHERE {where} AND position(:before in text) > 0")
        .bindparams(key=key, before=before, after=after, now=datetime.now(timezone.utc))
    )


def upgrade() -> None:
    """The agent no longer hands chats to a person: refunds go to the FAQ, "I want a person" and complaints to small talk."""
    for before, after in ROUTER:
        _replace("router.classify", before, after)
    _replace("reply", REPLY_OLD, REPLY_NEW, defaults_only=True)


def downgrade() -> None:
    """Puts the handoff intent back into the prompts."""
    _replace("reply", REPLY_NEW, REPLY_OLD, defaults_only=True)
    for before, after in reversed(ROUTER[1:]):
        _replace("router.classify", after, before)
    _replace("router.classify", "\n- faq:", "\n" + HANDOFF_LINE + "- faq:")
