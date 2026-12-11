"""add voice to conversation messages

Revision ID: f256ef59446f
Revises: 397a82549484
Create Date: 2026-12-11 16:49:06.159298

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = 'f256ef59446f'
down_revision: Union[str, Sequence[str], None] = '397a82549484'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # existing messages were all typed
    op.add_column("conversation_messages", sa.Column("voice", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("conversation_messages", "voice")
