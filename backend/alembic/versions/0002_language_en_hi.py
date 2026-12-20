"""reply language is English or Hindi: move 'hinglish' farmers to 'en'

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09 12:30:00
"""
from alembic import op


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE farmers SET language = 'en' WHERE language IS NULL OR language NOT IN ('en', 'hi')")


def downgrade() -> None:
    op.execute("UPDATE farmers SET language = 'hinglish' WHERE language = 'en'")
