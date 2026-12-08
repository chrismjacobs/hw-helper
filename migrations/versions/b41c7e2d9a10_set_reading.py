"""set reading (課文)

Revision ID: b41c7e2d9a10
Revises: 9d5204b8fda7
Create Date: 2026-12-08 10:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'b41c7e2d9a10'
down_revision = '9d5204b8fda7'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('sets', schema=None) as batch_op:
        batch_op.add_column(sa.Column(
            'reading', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True))


def downgrade():
    with op.batch_alter_table('sets', schema=None) as batch_op:
        batch_op.drop_column('reading')
