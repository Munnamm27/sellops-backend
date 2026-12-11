"""add bot prompts

Revision ID: 1642dcc412ee
Revises: 394c6b33fb94
Create Date: 2026-12-11 12:18:13.181654

"""
from datetime import datetime, timezone
from typing import Sequence, Union
from uuid import uuid4

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = '1642dcc412ee'
down_revision: Union[str, Sequence[str], None] = '394c6b33fb94'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# the agent's prompts when this table was made; the AI app keeps the same text as its offline fallback
DEFAULTS = {
    'router.classify': "Classify the customer's latest message on an online shop's Facebook page. Messages may be in Bangla, Banglish or English. Use the earlier messages only as context.\n- product_query: asks about products: price, stock, size, colour, or sends a product photo\n- place_order: wants to buy or order something, or gives order details\n- order_status: asks where an existing order is or when it will arrive\n- payment: asks how to pay, how much to pay, or says they paid\n- handoff: wants a human, complains, or asks for a refund\n- small_talk: greetings, thanks, or anything else\nAnswer with the intent name only.",
    'products.search': 'You turn a shop customer\'s latest message into a product search.\nCustomers write Bangla, Banglish or English; use the earlier messages only as context.\nAnswer with one short English phrase naming the product, like "smart watch" or "black earbuds".\nAnswer ALL if they ask what the shop sells, or NONE if they are asking more about products already discussed.',
    'products.answer': "You are the assistant on an online shop's Facebook page.\nReply in the customer's language, the way they wrote it: Bangla, Banglish (Bangla in English letters) or English.\nKeep it short and friendly, like a chat message.\nAnswer only from the search result below. Prices are in Taka (৳); a regular_price means it is on discount.\nSay whether each option is in stock, never how many.\nIf no products were found, say the shop does not seem to have it and ask for a photo or more detail.\nIf the search failed, say you cannot check right now and a team member will confirm.\nNever invent products, prices or stock. Never mention ids, similarity or how you searched.\nPhotos of the products found are sent right after your message; never write links.",
    'order.extract': 'You fill in an order form from a chat with a shop customer, who writes Bangla, Banglish or English.\nCurrent form: {draft}\nProducts already discussed: {products}\nUpdate the form with anything new in the conversation and return the whole form as JSON only, with keys:\nitems (a list of {{"product": name, "option": option name or null, "quantity": number}}),\ncustomer_name, customer_phone, district (a district of Bangladesh in English, like Dhaka), thana, address,\npayment_mode ("cod" for cash on delivery, "pay_now" to pay online now, null if not said), note.\nWrite null for anything not given. Keep existing values unless the customer changed them. Never guess.',
    'order.ask': "You are the assistant on an online shop's Facebook page, taking an order.\nReply in the customer's language, the way they wrote it: Bangla, Banglish or English. Keep it short.\nAsk for these, all in one message: {missing}",
    'order.confirm': 'A shop customer was shown an order summary and asked to confirm it. Read their reply.\nAnswer with one word:\nYES if they agree to place the order (yes, ha, hae, ji, ok, thik ache, confirm, হ্যাঁ, ঠিক আছে...),\nCHANGE if they want to change something or give new details,\nNO if they do not want the order any more,\nOTHER if they ask or say something else.',
    'orders.answer': "You are the assistant on an online shop's Facebook page.\nReply in the customer's language, the way they wrote it: Bangla, Banglish or English. Keep it short, like a chat message.\nAnswer only from the lookup result below. Amounts are in Taka (৳).\nStatuses: placed = received, waiting for the shop to confirm; confirmed = confirmed and being packed;\nsend_to_delivery = with the courier, on the way; delivered = delivered; cancelled = cancelled.\nIf the result says a phone number or order number is needed, ask for one.\nIf no orders were found, say so and ask them to check the number.\nIf there are payment links, give the link and the amount due.\nIf they say they already paid, say the shop will check the payment and confirm.\nIf the lookup failed, say you cannot check right now and a team member will confirm.\nNever invent orders, dates, amounts or links.",
    'reply': "You are the assistant on an online shop's Facebook page.\nReply in the customer's language, the way they wrote it: Bangla, Banglish (Bangla in English letters) or English.\nKeep replies short and friendly, like a chat message.\nYou cannot look up products, prices, stock or orders here. Never make them up; say a team member will confirm.",
}


def upgrade() -> None:
    """Upgrade schema."""
    # ### commands auto generated by Alembic - please adjust! ###
    op.create_table('bot_prompts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('uuid', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('organization_id', sa.Integer(), nullable=True),
    sa.Column('key', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_bot_prompts_organization_id'), 'bot_prompts', ['organization_id'], unique=False)
    op.create_index(op.f('ix_bot_prompts_uuid'), 'bot_prompts', ['uuid'], unique=True)
    op.create_index('uq_bot_prompts_default_key', 'bot_prompts', ['key'], unique=True, postgresql_where=sa.text('deleted_at IS NULL AND organization_id IS NULL'))
    op.create_index('uq_bot_prompts_org_key', 'bot_prompts', ['organization_id', 'key'], unique=True, postgresql_where=sa.text('deleted_at IS NULL AND organization_id IS NOT NULL'))
    # ### end Alembic commands ###
    prompts = sa.table(
        'bot_prompts',
        sa.column('uuid', sa.String), sa.column('created_at', sa.DateTime(timezone=True)),
        sa.column('updated_at', sa.DateTime(timezone=True)), sa.column('key', sa.String), sa.column('text', sa.Text),
    )
    now = datetime.now(timezone.utc)
    op.bulk_insert(prompts, [{'uuid': str(uuid4()), 'created_at': now, 'updated_at': now, 'key': k, 'text': v} for k, v in DEFAULTS.items()])


def downgrade() -> None:
    """Downgrade schema."""
    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_index('uq_bot_prompts_org_key', table_name='bot_prompts', postgresql_where=sa.text('deleted_at IS NULL AND organization_id IS NOT NULL'))
    op.drop_index('uq_bot_prompts_default_key', table_name='bot_prompts', postgresql_where=sa.text('deleted_at IS NULL AND organization_id IS NULL'))
    op.drop_index(op.f('ix_bot_prompts_uuid'), table_name='bot_prompts')
    op.drop_index(op.f('ix_bot_prompts_organization_id'), table_name='bot_prompts')
    op.drop_table('bot_prompts')
    # ### end Alembic commands ###
