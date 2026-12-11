"""add profile name to conversations

Revision ID: 678584e16084
Revises: f256ef59446f
Create Date: 2026-12-11 22:30:03.311428

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = '678584e16084'
down_revision: Union[str, Sequence[str], None] = 'f256ef59446f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("conversations", sa.Column("profile_name", sqlmodel.sql.sqltypes.AutoString(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("conversations", "profile_name")
