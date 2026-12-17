"""Homework Quest ring log: rings used (exchanged for rewards), balance banked at session end

Revision ID: a7c4e2f91d36
Revises: f3a91c6d2b58
Create Date: 2026-12-17

"""
from alembic import op
import sqlalchemy as sa

revision = 'a7c4e2f91d36'
down_revision = 'f3a91c6d2b58'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'quest_ring_uses',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('student_id', sa.Integer(), nullable=False),
        sa.Column('amount', sa.Integer(), nullable=False),
        sa.Column('note', sa.String(length=80), nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['student_id'], ['students.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['session_id'], ['quest_sessions.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('quest_ring_uses') as b:
        b.create_index(b.f('ix_quest_ring_uses_student_id'), ['student_id'], unique=False)
    with op.batch_alter_table('quest_sessions') as b:
        b.add_column(sa.Column('rings_end', sa.Integer(), nullable=True))


def downgrade():
    with op.batch_alter_table('quest_sessions') as b:
        b.drop_column('rings_end')
    with op.batch_alter_table('quest_ring_uses') as b:
        b.drop_index(b.f('ix_quest_ring_uses_student_id'))
    op.drop_table('quest_ring_uses')
