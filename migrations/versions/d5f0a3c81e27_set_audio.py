"""Recorded read-aloud clips: sets.audio

Revision ID: d5f0a3c81e27
Revises: c7a2e91f4b30
Create Date: 2026-12-10 10:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'd5f0a3c81e27'
down_revision = 'c7a2e91f4b30'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('sets', schema=None) as batch_op:
        batch_op.add_column(sa.Column('audio', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'),
                                      nullable=True))


def downgrade():
    with op.batch_alter_table('sets', schema=None) as batch_op:
        batch_op.drop_column('audio')
