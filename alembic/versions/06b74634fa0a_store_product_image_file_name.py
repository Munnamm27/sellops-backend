"""store product image file name

Revision ID: 06b74634fa0a
Revises: 124110a95077
Create Date: 2026-12-10 15:41:42.023556

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = '06b74634fa0a'
down_revision: Union[str, Sequence[str], None] = '124110a95077'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("products", "image_url", new_column_name="image")


def downgrade() -> None:
    op.alter_column("products", "image", new_column_name="image_url")
