"""Homework Quest tables (quest_*)

Revision ID: e8b3c5a17d42
Revises: d5f0a3c81e27
Create Date: 2026-12-10 18:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'e8b3c5a17d42'
down_revision = 'd5f0a3c81e27'
branch_labels = None
depends_on = None

JSONType = sa.JSON().with_variant(postgresql.JSONB(), 'postgresql')


def upgrade():
    op.create_table(
        'quest_profiles',
        sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('buddy_name', sa.String(30), nullable=False),
        sa.Column('buddy_color', sa.String(7), nullable=False),
        sa.Column('settings', JSONType, nullable=False),
        sa.Column('display_token', sa.String(64), nullable=False, unique=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        'quest_task_templates',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('owner_id', sa.Integer(), sa.ForeignKey('adults.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(60), nullable=False),
        sa.Column('icon', sa.String(16), nullable=False),
        sa.Column('kind', sa.String(8), nullable=False),
        sa.Column('default_levels', sa.Integer(), nullable=False),
        sa.Column('default_minutes_per_level', sa.Integer(), nullable=False),
        sa.Column('sort', sa.Integer(), nullable=False),
        sa.Column('archived', sa.Boolean(), nullable=False),
    )
    op.create_index('ix_quest_task_templates_owner_id', 'quest_task_templates', ['owner_id'])
    op.create_table(
        'quest_sessions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id', ondelete='CASCADE'), nullable=False),
        sa.Column('local_date', sa.Date(), nullable=False),
        sa.Column('status', sa.String(12), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_quest_sessions_student_id', 'quest_sessions', ['student_id'])
    op.create_table(
        'quest_session_tasks',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('session_id', sa.Integer(), sa.ForeignKey('quest_sessions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('template_id', sa.Integer(), sa.ForeignKey('quest_task_templates.id', ondelete='SET NULL'), nullable=True),
        sa.Column('name', sa.String(60), nullable=False),
        sa.Column('icon', sa.String(16), nullable=False),
        sa.Column('kind', sa.String(8), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('levels', sa.Integer(), nullable=False),
        sa.Column('minutes_per_level', sa.Integer(), nullable=False),
        sa.Column('set_id', sa.Integer(), sa.ForeignKey('sets.id', ondelete='SET NULL'), nullable=True),
        sa.Column('level_chars', JSONType, nullable=True),
    )
    op.create_index('ix_quest_session_tasks_session_id', 'quest_session_tasks', ['session_id'])
    op.create_table(
        'quest_events',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('session_id', sa.Integer(), sa.ForeignKey('quest_sessions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('ts_ms', sa.BigInteger(), nullable=False),
        sa.Column('type', sa.String(24), nullable=False),
        sa.Column('payload', JSONType, nullable=False),
        sa.Column('source', sa.String(8), nullable=False),
    )
    op.create_index('ix_quest_events_session_id', 'quest_events', ['session_id'])


def downgrade():
    op.drop_table('quest_events')
    op.drop_table('quest_session_tasks')
    op.drop_table('quest_sessions')
    op.drop_table('quest_task_templates')
    op.drop_table('quest_profiles')
