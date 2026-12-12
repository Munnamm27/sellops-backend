"""add view to product image embeddings

Revision ID: ab8ee7908473
Revises: 73f2c1c13ba0
Create Date: 2026-12-12 07:12:47.205470

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = 'ab8ee7908473'
down_revision: Union[str, Sequence[str], None] = '73f2c1c13ba0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # rows made before views existed embed the whole photo
    op.add_column('product_image_embeddings', sa.Column('view', sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default='full'))
    op.alter_column('product_image_embeddings', 'view', server_default=None)
    op.drop_index('uq_product_image_embeddings_product_active', table_name='product_image_embeddings', postgresql_where=sa.text('deleted_at IS NULL'))
    op.create_index('uq_product_image_embeddings_product_view_active', 'product_image_embeddings', ['product_id', 'view'], unique=True, postgresql_where=sa.text('deleted_at IS NULL'))


def downgrade() -> None:
    """Downgrade schema."""
    # keep only the whole-photo row per product, so the old one-per-product index fits
    op.execute("UPDATE product_image_embeddings SET deleted_at = now() WHERE view <> 'full' AND deleted_at IS NULL")
    op.drop_index('uq_product_image_embeddings_product_view_active', table_name='product_image_embeddings', postgresql_where=sa.text('deleted_at IS NULL'))
    op.create_index('uq_product_image_embeddings_product_active', 'product_image_embeddings', ['product_id'], unique=True, postgresql_where=sa.text('deleted_at IS NULL'))
    op.drop_column('product_image_embeddings', 'view')
