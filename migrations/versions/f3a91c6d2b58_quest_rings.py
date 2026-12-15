"""Homework Quest golden rings: banked total per student, balance at session start

Revision ID: f3a91c6d2b58
Revises: e8b3c5a17d42
Create Date: 2026-12-15

"""
from alembic import op
import sqlalchemy as sa

revision = 'f3a91c6d2b58'
down_revision = 'e8b3c5a17d42'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('quest_profiles') as b:
        b.add_column(sa.Column('rings', sa.Integer(), nullable=False, server_default='0'))
    with op.batch_alter_table('quest_sessions') as b:
        b.add_column(sa.Column('rings_start', sa.Integer(), nullable=False, server_default='0'))


def downgrade():
    with op.batch_alter_table('quest_sessions') as b:
        b.drop_column('rings_start')
    with op.batch_alter_table('quest_profiles') as b:
        b.drop_column('rings')
