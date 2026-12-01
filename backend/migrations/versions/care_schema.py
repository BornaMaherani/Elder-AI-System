"""Extend KAN-23 with task history and database-backed booking constraints."""

from alembic import op
import sqlalchemy as sa

revision = "care_schema"
down_revision = "kan23_base"
branch_labels = None
depends_on = None

BOOKED = "('CONFIRMED', 'IN_PROGRESS', 'COMPLETED')"
OWNER_INDEX = "uq_care_recipient_owner"


def upgrade() -> None:
    dialect = op.get_context().dialect.name
    if dialect not in {"sqlite", "postgresql"}:
        raise RuntimeError("The care schema supports SQLite and PostgreSQL.")

    if not op.get_context().as_sql:
        invalid_owner = op.get_bind().scalar(sa.text("""
            SELECT service.id FROM service_requests AS service
            LEFT JOIN care_recipients AS recipient ON recipient.id = service.recipient_id
            WHERE recipient.id IS NULL OR service.family_user_id <> recipient.family_user_id
            LIMIT 1
        """))
        if invalid_owner is not None:
            raise RuntimeError("Reconcile service requests whose family does not own the recipient.")

    op.add_column("service_requests", sa.Column("starts_at", sa.DateTime(timezone=True)))
    op.add_column("service_requests", sa.Column("ends_at", sa.DateTime(timezone=True)))
    op.create_index(OWNER_INDEX, "care_recipients", ["id", "family_user_id"], unique=True)
    booked = sa.text(f"status IN {BOOKED}")
    op.create_index(
        "uq_service_requests_booked_slot",
        "service_requests",
        ["caregiver_user_id", "scheduled_slot"],
        unique=True,
        sqlite_where=booked,
        postgresql_where=booked,
    )
    op.create_table(
        "task_status_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("task_id", sa.Integer(), sa.ForeignKey("daily_tasks.id"), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING", "COMPLETED", "MISSED", "NEEDS_FOLLOW_UP",
                native_enum=False, create_constraint=True, name="ck_task_event_status",
            ),
            nullable=False,
        ),
        sa.Column("changed_by_user_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_task_status_events_task_time", "task_status_events", ["task_id", "changed_at", "id"]
    )
    op.execute(
        """
        INSERT INTO task_status_events (task_id, status, changed_by_user_id, changed_at)
        SELECT id, CAST(status AS VARCHAR(15)), last_updated_by_id, last_updated_at
        FROM daily_tasks WHERE last_updated_at IS NOT NULL
        """
    )
    if dialect == "postgresql":
        _prepare_postgres()
    else:
        _prepare_sqlite()


def _prepare_postgres() -> None:
    op.execute(
        """
        ALTER TABLE service_requests
        ADD CONSTRAINT fk_service_requests_recipient_owner
        FOREIGN KEY (recipient_id, family_user_id) REFERENCES care_recipients (id, family_user_id),
        ADD CONSTRAINT ck_service_requests_window CHECK (
            (starts_at IS NULL AND ends_at IS NULL)
            OR (starts_at IS NOT NULL AND ends_at IS NOT NULL AND starts_at < ends_at)
        )
        """
    )
    op.execute(
        f"""
        ALTER TABLE service_requests ADD CONSTRAINT ex_service_requests_caregiver_window
        EXCLUDE USING gist (
            int8range(CAST(caregiver_user_id AS bigint), CAST(caregiver_user_id AS bigint) + 1) WITH &&,
            tstzrange(starts_at, ends_at, '[)') WITH &&
        ) WHERE (starts_at IS NOT NULL AND status IN {BOOKED})
        """
    )
    op.execute(
        """
        CREATE FUNCTION log_task_status_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            INSERT INTO task_status_events (task_id, status, changed_by_user_id, changed_at)
            VALUES (NEW.id, CAST(NEW.status AS VARCHAR(15)), NEW.last_updated_by_id,
                    COALESCE(NEW.last_updated_at, CURRENT_TIMESTAMP));
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER log_task_status_change AFTER UPDATE OF status ON daily_tasks
        FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status)
        EXECUTE FUNCTION log_task_status_change()
        """
    )


def _prepare_sqlite() -> None:
    for action, event, exclude_self in (
        ("insert", "INSERT", ""),
        (
            "update", "UPDATE OF recipient_id, family_user_id, caregiver_user_id, starts_at, ends_at, status",
            "AND booked.id <> OLD.id",
        ),
    ):
        op.execute(
            f"""
            CREATE TRIGGER service_requests_validate_{action}
            BEFORE {event} ON service_requests
            BEGIN
                SELECT RAISE(ABORT, 'Service request family does not own the recipient')
                WHERE NOT EXISTS (
                    SELECT 1 FROM care_recipients
                    WHERE id = NEW.recipient_id AND family_user_id = NEW.family_user_id
                );
                SELECT RAISE(ABORT, 'Invalid caregiver booking window')
                WHERE (NEW.starts_at IS NULL) <> (NEW.ends_at IS NULL)
                   OR NEW.starts_at >= NEW.ends_at;
                SELECT RAISE(ABORT, 'Overlapping caregiver bookings')
                WHERE NEW.starts_at IS NOT NULL AND NEW.status IN {BOOKED} AND EXISTS (
                    SELECT 1 FROM service_requests AS booked
                    WHERE booked.caregiver_user_id = NEW.caregiver_user_id
                      AND booked.status IN {BOOKED}
                      AND booked.starts_at < NEW.ends_at
                      AND NEW.starts_at < booked.ends_at
                      {exclude_self}
                );
            END
            """
        )
    op.execute(
        """
        CREATE TRIGGER care_recipients_preserve_request_owner
        BEFORE UPDATE OF family_user_id ON care_recipients
        WHEN NEW.family_user_id <> OLD.family_user_id AND EXISTS (
            SELECT 1 FROM service_requests WHERE recipient_id = OLD.id
        )
        BEGIN
            SELECT RAISE(ABORT, 'Care recipient has service requests');
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER log_task_status_change AFTER UPDATE OF status ON daily_tasks
        WHEN OLD.status <> NEW.status
        BEGIN
            INSERT INTO task_status_events (task_id, status, changed_by_user_id, changed_at)
            VALUES (NEW.id, NEW.status, NEW.last_updated_by_id,
                    COALESCE(NEW.last_updated_at, STRFTIME('%Y-%m-%d %H:%M:%f', 'now')));
        END
        """
    )


def downgrade() -> None:
    if op.get_context().dialect.name == "postgresql":
        op.execute("DROP TRIGGER log_task_status_change ON daily_tasks")
        op.execute("DROP FUNCTION log_task_status_change()")
        for constraint in (
            "ck_service_requests_window",
            "ex_service_requests_caregiver_window",
            "fk_service_requests_recipient_owner",
        ):
            op.drop_constraint(constraint, "service_requests")
    else:
        for trigger in (
            "log_task_status_change",
            "care_recipients_preserve_request_owner",
            "service_requests_validate_insert",
            "service_requests_validate_update",
        ):
            op.execute(f"DROP TRIGGER {trigger}")
    op.drop_table("task_status_events")
    op.drop_index("uq_service_requests_booked_slot", table_name="service_requests")
    op.drop_index(OWNER_INDEX, table_name="care_recipients")
    op.drop_column("service_requests", "ends_at")
    op.drop_column("service_requests", "starts_at")
