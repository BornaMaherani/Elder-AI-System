"""Create initial home care schema

Revision ID: 0001
Revises: None
"""

from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'care_centers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=160), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'roles',
        sa.Column('code', sa.String(length=20), nullable=False),
        sa.CheckConstraint("code IN ('family', 'caregiver', 'center_manager')", name='ck_roles_code'),
        sa.PrimaryKeyConstraint('code')
    )
    op.create_table(
        'skills',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name')
    )
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('username', sa.String(length=80), nullable=False),
        sa.Column('role_code', sa.String(length=20), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('full_name', sa.String(length=160), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('failed_login_attempts', sa.Integer(), server_default='0', nullable=False),
        sa.Column('locked_until', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint('failed_login_attempts >= 0', name='ck_users_login_attempts'),
        sa.CheckConstraint('length(trim(password_hash)) > 0', name='ck_users_password_hash'),
        sa.CheckConstraint('length(trim(username)) > 0', name='ck_users_username'),
        sa.ForeignKeyConstraint(['role_code'], ['roles.code']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('id', 'role_code', name='uq_users_id_role'),
        sa.UniqueConstraint('username')
    )
    op.create_table(
        'care_recipients',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('owner_user_id', sa.Integer(), nullable=False),
        sa.Column('owner_role_code', sa.String(length=20), server_default='family', nullable=False),
        sa.Column('full_name', sa.String(length=160), nullable=False),
        sa.Column('birth_date', sa.Date(), nullable=True),
        sa.Column('approximate_area', sa.String(length=120), nullable=True),
        sa.Column('care_needs', sa.Text(), nullable=True),
        sa.Column('daily_plan', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint("owner_role_code = 'family'", name='ck_care_recipients_owner_role'),
        sa.ForeignKeyConstraint(['owner_user_id', 'owner_role_code'], ['users.id', 'users.role_code'], name='fk_care_recipients_owner_role'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('id', 'owner_user_id', name='uq_care_recipients_id_owner')
    )
    op.create_index(op.f('ix_care_recipients_owner_user_id'), 'care_recipients', ['owner_user_id'], unique=False)
    op.create_table(
        'caregivers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('role_code', sa.String(length=20), server_default='caregiver', nullable=False),
        sa.Column('center_id', sa.Integer(), nullable=False),
        sa.Column('full_name', sa.String(length=160), nullable=False),
        sa.Column('approximate_area', sa.String(length=120), nullable=False),
        sa.Column('experience', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.CheckConstraint("role_code = 'caregiver'", name='ck_caregivers_role'),
        sa.ForeignKeyConstraint(['center_id'], ['care_centers.id']),
        sa.ForeignKeyConstraint(['user_id', 'role_code'], ['users.id', 'users.role_code'], name='fk_caregivers_account_role'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id')
    )
    op.create_index(op.f('ix_caregivers_center_id'), 'caregivers', ['center_id'], unique=False)
    op.create_table(
        'center_managers',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('role_code', sa.String(length=20), server_default='center_manager', nullable=False),
        sa.Column('center_id', sa.Integer(), nullable=False),
        sa.CheckConstraint("role_code = 'center_manager'", name='ck_center_managers_role'),
        sa.ForeignKeyConstraint(['center_id'], ['care_centers.id']),
        sa.ForeignKeyConstraint(['user_id', 'role_code'], ['users.id', 'users.role_code'], name='fk_center_managers_account_role'),
        sa.PrimaryKeyConstraint('user_id')
    )
    op.create_index(op.f('ix_center_managers_center_id'), 'center_managers', ['center_id'], unique=False)
    op.create_table(
        'security_audit_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('event_type', sa.String(length=60), nullable=False),
        sa.Column('occurred_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_security_audit_logs_user_time', 'security_audit_logs', ['user_id', 'occurred_at'], unique=False)
    op.create_table(
        'care_contacts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('care_recipient_id', sa.Integer(), nullable=False),
        sa.Column('full_name', sa.String(length=160), nullable=False),
        sa.Column('phone', sa.String(length=32), nullable=False),
        sa.Column('relationship', sa.String(length=80), nullable=True),
        sa.CheckConstraint('length(trim(phone)) > 0', name='ck_care_contacts_phone'),
        sa.ForeignKeyConstraint(['care_recipient_id'], ['care_recipients.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_care_contacts_care_recipient_id'), 'care_contacts', ['care_recipient_id'], unique=False)
    op.create_table(
        'care_tasks',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('care_recipient_id', sa.Integer(), nullable=False),
        sa.Column('responsible_user_id', sa.Integer(), nullable=False),
        sa.Column('created_by_user_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=160), nullable=False),
        sa.Column('kind', sa.String(length=24), nullable=False),
        sa.Column('importance', sa.String(length=12), server_default='normal', nullable=False),
        sa.Column('scheduled_at', sa.DateTime(), nullable=False),
        sa.Column('medication_name', sa.String(length=160), nullable=True),
        sa.Column('instructions', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint("(kind = 'medication_reminder' AND medication_name IS NOT NULL AND length(trim(medication_name)) > 0) OR (kind <> 'medication_reminder' AND medication_name IS NULL)", name='ck_care_tasks_medication_name'),
        sa.CheckConstraint("importance IN ('normal', 'important')", name='ck_care_tasks_importance'),
        sa.CheckConstraint("kind IN ('medication_reminder', 'meal', 'walk', 'visit', 'other')", name='ck_care_tasks_kind'),
        sa.ForeignKeyConstraint(['care_recipient_id'], ['care_recipients.id']),
        sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['responsible_user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_care_tasks_importance_schedule', 'care_tasks', ['importance', 'scheduled_at'], unique=False)
    op.create_index('ix_care_tasks_recipient_schedule', 'care_tasks', ['care_recipient_id', 'scheduled_at'], unique=False)
    op.create_index(op.f('ix_care_tasks_responsible_user_id'), 'care_tasks', ['responsible_user_id'], unique=False)
    op.create_table(
        'caregiver_availabilities',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('caregiver_id', sa.Integer(), nullable=False),
        sa.Column('starts_at', sa.DateTime(), nullable=False),
        sa.Column('ends_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint('starts_at < ends_at', name='ck_caregiver_availabilities_window'),
        sa.ForeignKeyConstraint(['caregiver_id'], ['caregivers.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('caregiver_id', 'starts_at', 'ends_at', name='uq_caregiver_availabilities_window')
    )
    op.create_table(
        'caregiver_skills',
        sa.Column('caregiver_id', sa.Integer(), nullable=False),
        sa.Column('skill_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['caregiver_id'], ['caregivers.id']),
        sa.ForeignKeyConstraint(['skill_id'], ['skills.id']),
        sa.PrimaryKeyConstraint('caregiver_id', 'skill_id')
    )
    op.create_index(op.f('ix_caregiver_skills_skill_id'), 'caregiver_skills', ['skill_id'], unique=False)
    op.create_table(
        'service_requests',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('care_recipient_id', sa.Integer(), nullable=False),
        sa.Column('requester_user_id', sa.Integer(), nullable=False),
        sa.Column('caregiver_id', sa.Integer(), nullable=False),
        sa.Column('need_description', sa.Text(), nullable=False),
        sa.Column('approximate_area', sa.String(length=120), nullable=True),
        sa.Column('starts_at', sa.DateTime(), nullable=False),
        sa.Column('ends_at', sa.DateTime(), nullable=False),
        sa.Column('status', sa.String(length=16), server_default='submitted', nullable=False),
        sa.Column('submitted_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint("status IN ('submitted', 'confirmed', 'in_progress', 'completed', 'cancelled', 'rejected')", name='ck_service_requests_status'),
        sa.CheckConstraint('length(trim(need_description)) > 0', name='ck_service_requests_description'),
        sa.CheckConstraint('starts_at < ends_at', name='ck_service_requests_window'),
        sa.ForeignKeyConstraint(['care_recipient_id', 'requester_user_id'], ['care_recipients.id', 'care_recipients.owner_user_id'], name='fk_service_requests_recipient_owner'),
        sa.ForeignKeyConstraint(['caregiver_id'], ['caregivers.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_service_requests_caregiver_window', 'service_requests', ['caregiver_id', 'starts_at', 'ends_at'], unique=False)
    op.create_index('ix_service_requests_requester_recipient', 'service_requests', ['requester_user_id', 'care_recipient_id'], unique=False)
    op.create_table(
        'daily_reports',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('service_request_id', sa.Integer(), nullable=False),
        sa.Column('author_user_id', sa.Integer(), nullable=False),
        sa.Column('task_summary', sa.Text(), nullable=False),
        sa.Column('observations', sa.Text(), nullable=True),
        sa.Column('follow_up', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['author_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['service_request_id'], ['service_requests.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_daily_reports_request_time', 'daily_reports', ['service_request_id', 'created_at'], unique=False)
    op.create_table(
        'task_status_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('task_id', sa.Integer(), nullable=False),
        sa.Column('changed_by_user_id', sa.Integer(), nullable=True),
        sa.Column('source', sa.String(length=8), server_default='user', nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('changed_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint("(source = 'user' AND changed_by_user_id IS NOT NULL) OR (source = 'system' AND changed_by_user_id IS NULL)", name='ck_task_status_events_actor'),
        sa.CheckConstraint("status IN ('completed', 'missed', 'needs_follow_up')", name='ck_task_status_events_status'),
        sa.ForeignKeyConstraint(['changed_by_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['task_id'], ['care_tasks.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_task_status_events_task_time', 'task_status_events', ['task_id', 'changed_at', 'id'], unique=False)

    op.bulk_insert(
        sa.table("roles", sa.column("code", sa.String(20))),
        [{"code": "family"}, {"code": "caregiver"}, {"code": "center_manager"}],
    )
    op.execute(
        """
        CREATE VIEW care_task_current_status AS
        SELECT task.id AS task_id,
               COALESCE(latest.status, 'pending') AS status,
               latest.changed_at,
               latest.changed_by_user_id,
               latest.source
        FROM care_tasks AS task
        LEFT JOIN task_status_events AS latest ON latest.id = (
            SELECT event.id FROM task_status_events AS event
            WHERE event.task_id = task.id
            ORDER BY event.changed_at DESC, event.id DESC
            LIMIT 1
        )
        """
    )
    _prevent_overlapping_bookings()


def _prevent_overlapping_bookings() -> None:
    dialect = op.get_context().dialect.name
    active_statuses = "'confirmed', 'in_progress', 'completed'"
    if dialect == "postgresql":
        # A unit range per caregiver gives GiST equality semantics without an extension.
        op.execute(
            f"""
            ALTER TABLE service_requests ADD CONSTRAINT ex_service_requests_caregiver_slot
            EXCLUDE USING gist (
                int8range(CAST(caregiver_id AS bigint), CAST(caregiver_id AS bigint) + 1) WITH &&,
                tsrange(starts_at, ends_at, '[)') WITH &&
            ) WHERE (status IN ({active_statuses}))
            """
        )
    elif dialect == "sqlite":
        for action, event, exclude_self in (
            ("insert", "INSERT", ""),
            ("update", "UPDATE OF caregiver_id, starts_at, ends_at, status",
             "AND booked.id <> OLD.id"),
        ):
            op.execute(
                f"""
                CREATE TRIGGER service_requests_no_overlap_{action}
                BEFORE {event} ON service_requests
                WHEN NEW.status IN ({active_statuses}) AND EXISTS (
                    SELECT 1 FROM service_requests AS booked
                    WHERE booked.caregiver_id = NEW.caregiver_id
                      AND booked.status IN ({active_statuses})
                      AND booked.starts_at < NEW.ends_at
                      AND NEW.starts_at < booked.ends_at
                      {exclude_self}
                )
                BEGIN
                    SELECT RAISE(ABORT, 'Overlapping caregiver bookings');
                END
                """
            )
    else:
        raise RuntimeError("The schema supports SQLite and PostgreSQL.")


def downgrade() -> None:
    op.execute("DROP VIEW care_task_current_status")
    op.drop_table('task_status_events')
    op.drop_table('daily_reports')
    op.drop_table('service_requests')
    op.drop_table('caregiver_skills')
    op.drop_table('caregiver_availabilities')
    op.drop_table('care_tasks')
    op.drop_table('care_contacts')
    op.drop_table('security_audit_logs')
    op.drop_table('center_managers')
    op.drop_table('caregivers')
    op.drop_table('care_recipients')
    op.drop_table('users')
    op.drop_table('skills')
    op.drop_table('roles')
    op.drop_table('care_centers')
