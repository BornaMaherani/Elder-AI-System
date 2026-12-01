"""Baseline for the KAN-23 application schema

Revision ID: kan23_base
Revises: None
"""

from alembic import op
import sqlalchemy as sa


revision = 'kan23_base'
down_revision = None
branch_labels = None
depends_on = None


LEGACY_COLUMNS = {
    "users": "id username password_hash role full_name phone failed_login_attempts locked_until created_at",
    "care_recipients": "id family_user_id full_name age care_needs daily_routine emergency_contacts created_at",
    "caregiver_profiles": "id user_id skills experience_years approx_zone available_slots booked_slots",
    "service_requests": "id recipient_id family_user_id caregiver_user_id scheduled_slot notes status created_at updated_at",
    "daily_tasks": "id recipient_id assigned_caregiver_id title task_type due_time priority status delay_alert_sent last_updated_by_id last_updated_at",
    "daily_reports": "id recipient_id caregiver_user_id report_text observed_changes needs_follow_up created_at",
    "reviews": "id service_request_id family_user_id rating comment created_at",
    "security_audit_logs": "id username event_type details created_at",
}


def upgrade() -> None:
    if not op.get_context().as_sql:
        inspector = sa.inspect(op.get_bind())
        existing = set(inspector.get_table_names()) & LEGACY_COLUMNS.keys()
        if existing:
            incompatible = sorted(
                name for name, columns in LEGACY_COLUMNS.items()
                if name not in existing
                or {column["name"] for column in inspector.get_columns(name)} != set(columns.split())
            )
            if incompatible:
                raise RuntimeError(
                    "Database does not match the legacy KAN-23 schema: "
                    + ", ".join(incompatible)
                )
            return

    op.create_table(
        'security_audit_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('username', sa.String(length=64), nullable=True),
        sa.Column('event_type', sa.String(length=64), nullable=False),
        sa.Column('details', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_security_audit_logs_id'), 'security_audit_logs', ['id'], unique=False)
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('username', sa.String(length=64), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('role', sa.Enum('FAMILY', 'CAREGIVER', 'CENTER_MANAGER', name='userrole'), nullable=False),
        sa.Column('full_name', sa.String(length=120), nullable=False),
        sa.Column('phone', sa.String(length=32), nullable=True),
        sa.Column('failed_login_attempts', sa.Integer(), nullable=False),
        sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_users_id'), 'users', ['id'], unique=False)
    op.create_index(op.f('ix_users_username'), 'users', ['username'], unique=True)
    op.create_table(
        'care_recipients',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('family_user_id', sa.Integer(), nullable=False),
        sa.Column('full_name', sa.String(length=120), nullable=False),
        sa.Column('age', sa.Integer(), nullable=False),
        sa.Column('care_needs', sa.Text(), nullable=True),
        sa.Column('daily_routine', sa.Text(), nullable=True),
        sa.Column('emergency_contacts', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['family_user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_care_recipients_family_user_id'), 'care_recipients', ['family_user_id'], unique=False)
    op.create_index(op.f('ix_care_recipients_id'), 'care_recipients', ['id'], unique=False)
    op.create_table(
        'caregiver_profiles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('skills', sa.Text(), nullable=False),
        sa.Column('experience_years', sa.Integer(), nullable=False),
        sa.Column('approx_zone', sa.String(length=100), nullable=False),
        sa.Column('available_slots', sa.Text(), nullable=False),
        sa.Column('booked_slots', sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id')
    )
    op.create_index(op.f('ix_caregiver_profiles_id'), 'caregiver_profiles', ['id'], unique=False)
    op.create_table(
        'daily_reports',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('recipient_id', sa.Integer(), nullable=False),
        sa.Column('caregiver_user_id', sa.Integer(), nullable=False),
        sa.Column('report_text', sa.Text(), nullable=False),
        sa.Column('observed_changes', sa.Text(), nullable=True),
        sa.Column('needs_follow_up', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['caregiver_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['recipient_id'], ['care_recipients.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_daily_reports_id'), 'daily_reports', ['id'], unique=False)
    op.create_table(
        'daily_tasks',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('recipient_id', sa.Integer(), nullable=False),
        sa.Column('assigned_caregiver_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=160), nullable=False),
        sa.Column('task_type', sa.String(length=50), nullable=False),
        sa.Column('due_time', sa.DateTime(timezone=True), nullable=False),
        sa.Column('priority', sa.Enum('NORMAL', 'IMPORTANT', name='taskpriority'), nullable=False),
        sa.Column('status', sa.Enum('PENDING', 'COMPLETED', 'MISSED', 'NEEDS_FOLLOW_UP', name='taskstatus'), nullable=False),
        sa.Column('delay_alert_sent', sa.Boolean(), nullable=False),
        sa.Column('last_updated_by_id', sa.Integer(), nullable=True),
        sa.Column('last_updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['assigned_caregiver_id'], ['users.id']),
        sa.ForeignKeyConstraint(['last_updated_by_id'], ['users.id']),
        sa.ForeignKeyConstraint(['recipient_id'], ['care_recipients.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_daily_tasks_id'), 'daily_tasks', ['id'], unique=False)
    op.create_table(
        'service_requests',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('recipient_id', sa.Integer(), nullable=False),
        sa.Column('family_user_id', sa.Integer(), nullable=False),
        sa.Column('caregiver_user_id', sa.Integer(), nullable=False),
        sa.Column('scheduled_slot', sa.String(length=100), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('status', sa.Enum('SUBMITTED', 'CONFIRMED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED', name='servicerequeststatus'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['caregiver_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['family_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['recipient_id'], ['care_recipients.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_service_requests_id'), 'service_requests', ['id'], unique=False)
    op.create_table(
        'reviews',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('service_request_id', sa.Integer(), nullable=False),
        sa.Column('family_user_id', sa.Integer(), nullable=False),
        sa.Column('rating', sa.Integer(), nullable=False),
        sa.Column('comment', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['family_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['service_request_id'], ['service_requests.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('service_request_id')
    )
    op.create_index(op.f('ix_reviews_id'), 'reviews', ['id'], unique=False)


def downgrade() -> None:
    op.drop_table('reviews')
    op.drop_table('service_requests')
    op.drop_table('daily_tasks')
    op.drop_table('daily_reports')
    op.drop_table('caregiver_profiles')
    op.drop_table('care_recipients')
    op.drop_table('users')
    op.drop_table('security_audit_logs')
    if op.get_context().dialect.name == "postgresql":
        for enum_name in ("servicerequeststatus", "taskstatus", "taskpriority", "userrole"):
            op.execute(f"DROP TYPE {enum_name}")
