"""WhatsApp: remember each farmer's WhatsApp id and the time of their latest message

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-09 16:00:00
"""
import sqlalchemy as sa
from alembic import op


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('farmers', schema=None) as batch_op:
        batch_op.add_column(sa.Column('whatsapp_id', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('whatsapp_last_inbound_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_unique_constraint('uq_farmers_whatsapp_id', ['whatsapp_id'])


def downgrade() -> None:
    with op.batch_alter_table('farmers', schema=None) as batch_op:
        batch_op.drop_constraint('uq_farmers_whatsapp_id', type_='unique')
        batch_op.drop_column('whatsapp_last_inbound_at')
        batch_op.drop_column('whatsapp_id')
