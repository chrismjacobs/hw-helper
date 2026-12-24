"""Bubble Blaster shop: helpers bought with rings, held per student

Revision ID: b9e4d2a6c013
Revises: a7c4e2f91d36
Create Date: 2026-12-24

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'b9e4d2a6c013'
down_revision = 'a7c4e2f91d36'
branch_labels = None
depends_on = None

JSONType = sa.JSON().with_variant(postgresql.JSONB(), 'postgresql')


def upgrade():
    with op.batch_alter_table('quest_profiles') as b:
        b.add_column(sa.Column('shop_items', JSONType, nullable=False, server_default='{}'))


def downgrade():
    with op.batch_alter_table('quest_profiles') as b:
        b.drop_column('shop_items')
