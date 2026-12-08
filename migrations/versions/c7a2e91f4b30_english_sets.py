"""English spelling sets: sets.lang, wider set_items.char

Revision ID: c7a2e91f4b30
Revises: b41c7e2d9a10
Create Date: 2026-12-09 10:00:00

"""
from alembic import op
import sqlalchemy as sa

revision = 'c7a2e91f4b30'
down_revision = 'b41c7e2d9a10'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('sets', schema=None) as batch_op:
        batch_op.add_column(sa.Column('lang', sa.String(length=2), server_default='zh', nullable=False))
    with op.batch_alter_table('set_items', schema=None) as batch_op:
        batch_op.alter_column('char', existing_type=sa.String(length=1), type_=sa.String(length=32),
                              existing_nullable=False)


def downgrade():
    op.execute("DELETE FROM set_items WHERE set_id IN (SELECT id FROM sets WHERE lang = 'en')")
    with op.batch_alter_table('set_items', schema=None) as batch_op:
        batch_op.alter_column('char', existing_type=sa.String(length=32), type_=sa.String(length=1),
                              existing_nullable=False)
    with op.batch_alter_table('sets', schema=None) as batch_op:
        batch_op.drop_column('lang')
