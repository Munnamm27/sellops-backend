"""add payment approval

Revision ID: 2456fcc3a73f
Revises: a3d3769347e2
Create Date: 2026-12-10 16:55:41.394933

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = '2456fcc3a73f'
down_revision: Union[str, Sequence[str], None] = 'a3d3769347e2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # payments recorded before approval existed already count as paid
    op.add_column('payments', sa.Column('status', sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default='approved'))
    op.alter_column('payments', 'status', server_default=None)
    op.add_column('payments', sa.Column('reviewed_by', sa.Integer(), nullable=True))
    op.add_column('payments', sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key('fk_payments_reviewer', 'payments', 'users', ['reviewed_by'], ['id'])
    op.create_check_constraint('ck_payments_status', 'payments', "status IN ('pending', 'approved', 'rejected')")
    # a rejected entry no longer holds on to its transaction ID
    op.drop_index('uq_payments_transaction_active', table_name='payments')
    op.create_index(
        'uq_payments_transaction_active', 'payments', ['method_id', 'transaction_id'], unique=True,
        postgresql_where=sa.text("deleted_at IS NULL AND status <> 'rejected'"),
    )


def downgrade() -> None:
    """Downgrade schema. Fails if a rejected entry shares a transaction ID with a later one."""
    op.drop_index('uq_payments_transaction_active', table_name='payments')
    op.create_index(
        'uq_payments_transaction_active', 'payments', ['method_id', 'transaction_id'], unique=True,
        postgresql_where=sa.text('deleted_at IS NULL'),
    )
    op.drop_constraint('ck_payments_status', 'payments')
    op.drop_constraint('fk_payments_reviewer', 'payments', type_='foreignkey')
    op.drop_column('payments', 'reviewed_at')
    op.drop_column('payments', 'reviewed_by')
    op.drop_column('payments', 'status')
