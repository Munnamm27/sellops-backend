"""add estimated delivery date to orders

Revision ID: 3a2d425c01ba
Revises: 5584018e7b5b
Create Date: 2026-12-12 08:33:03.572004

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = '3a2d425c01ba'
down_revision: Union[str, Sequence[str], None] = '5584018e7b5b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('orders', sa.Column('estimated_delivery_date', sa.Date(), nullable=True))
    # orders placed before: their order date in Bangladesh, plus 3 days for Dhaka and 5 elsewhere
    op.execute(
        "UPDATE orders SET estimated_delivery_date = (created_at AT TIME ZONE 'Asia/Dhaka')::date"
        " + CASE WHEN district = 'Dhaka' THEN 3 ELSE 5 END"
    )
    op.alter_column('orders', 'estimated_delivery_date', nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('orders', 'estimated_delivery_date')
