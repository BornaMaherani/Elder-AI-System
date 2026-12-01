from datetime import UTC, date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    true,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


class UtcDateTime(TypeDecorator):
    """Persist UTC on both engines and expose aware datetimes to callers."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.utcoffset() is None:
            raise ValueError("A timezone-aware datetime is required.")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None else None


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (
        CheckConstraint(
            "code IN ('family', 'caregiver', 'center_manager')", name="ck_roles_code"
        ),
    )

    code: Mapped[str] = mapped_column(String(20), primary_key=True)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("id", "role_code", name="uq_users_id_role"),
        CheckConstraint("length(trim(username)) > 0", name="ck_users_username"),
        CheckConstraint("length(trim(password_hash)) > 0", name="ck_users_password_hash"),
        CheckConstraint("failed_login_attempts >= 0", name="ck_users_login_attempts"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    role_code: Mapped[str] = mapped_column(ForeignKey("roles.code"))
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(160))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
    failed_login_attempts: Mapped[int] = mapped_column(server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(UtcDateTime())
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utc_now)


class CareCenter(Base):
    __tablename__ = "care_centers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))


class CenterManager(Base):
    __tablename__ = "center_managers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "role_code"], ["users.id", "users.role_code"],
            name="fk_center_managers_account_role",
        ),
        CheckConstraint("role_code = 'center_manager'", name="ck_center_managers_role"),
    )

    user_id: Mapped[int] = mapped_column(primary_key=True)
    role_code: Mapped[str] = mapped_column(String(20), server_default="center_manager")
    center_id: Mapped[int] = mapped_column(ForeignKey("care_centers.id"), index=True)


class Caregiver(Base):
    __tablename__ = "caregivers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "role_code"], ["users.id", "users.role_code"],
            name="fk_caregivers_account_role",
        ),
        CheckConstraint("role_code = 'caregiver'", name="ck_caregivers_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(unique=True)
    role_code: Mapped[str] = mapped_column(String(20), server_default="caregiver")
    center_id: Mapped[int] = mapped_column(ForeignKey("care_centers.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    approximate_area: Mapped[str] = mapped_column(String(120))
    experience: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)


class CaregiverSkill(Base):
    __tablename__ = "caregiver_skills"

    caregiver_id: Mapped[int] = mapped_column(ForeignKey("caregivers.id"), primary_key=True)
    skill_id: Mapped[int] = mapped_column(
        ForeignKey("skills.id"), primary_key=True, index=True
    )


class CaregiverAvailability(Base):
    __tablename__ = "caregiver_availabilities"
    __table_args__ = (
        CheckConstraint("starts_at < ends_at", name="ck_caregiver_availabilities_window"),
        UniqueConstraint(
            "caregiver_id", "starts_at", "ends_at", name="uq_caregiver_availabilities_window"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    caregiver_id: Mapped[int] = mapped_column(ForeignKey("caregivers.id"))
    starts_at: Mapped[datetime] = mapped_column(UtcDateTime())
    ends_at: Mapped[datetime] = mapped_column(UtcDateTime())


class CareRecipient(Base):
    __tablename__ = "care_recipients"
    __table_args__ = (
        ForeignKeyConstraint(
            ["owner_user_id", "owner_role_code"], ["users.id", "users.role_code"],
            name="fk_care_recipients_owner_role",
        ),
        CheckConstraint("owner_role_code = 'family'", name="ck_care_recipients_owner_role"),
        UniqueConstraint("id", "owner_user_id", name="uq_care_recipients_id_owner"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_user_id: Mapped[int] = mapped_column(index=True)
    owner_role_code: Mapped[str] = mapped_column(String(20), server_default="family")
    full_name: Mapped[str] = mapped_column(String(160))
    birth_date: Mapped[date | None] = mapped_column(Date)
    approximate_area: Mapped[str | None] = mapped_column(String(120))
    care_needs: Mapped[str | None] = mapped_column(Text)
    daily_plan: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utc_now)


class CareContact(Base):
    __tablename__ = "care_contacts"
    __table_args__ = (
        CheckConstraint("length(trim(phone)) > 0", name="ck_care_contacts_phone"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    care_recipient_id: Mapped[int] = mapped_column(ForeignKey("care_recipients.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str] = mapped_column(String(32))
    relationship: Mapped[str | None] = mapped_column(String(80))


class CareTask(Base):
    __tablename__ = "care_tasks"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('medication_reminder', 'meal', 'walk', 'visit', 'other')",
            name="ck_care_tasks_kind",
        ),
        CheckConstraint(
            "importance IN ('normal', 'important')", name="ck_care_tasks_importance"
        ),
        CheckConstraint(
            "(kind = 'medication_reminder' AND medication_name IS NOT NULL "
            "AND length(trim(medication_name)) > 0) OR "
            "(kind <> 'medication_reminder' AND medication_name IS NULL)",
            name="ck_care_tasks_medication_name",
        ),
        Index("ix_care_tasks_recipient_schedule", "care_recipient_id", "scheduled_at"),
        Index("ix_care_tasks_importance_schedule", "importance", "scheduled_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    care_recipient_id: Mapped[int] = mapped_column(ForeignKey("care_recipients.id"))
    responsible_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(24))
    importance: Mapped[str] = mapped_column(String(12), server_default="normal")
    scheduled_at: Mapped[datetime] = mapped_column(UtcDateTime())
    medication_name: Mapped[str | None] = mapped_column(String(160))
    instructions: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utc_now)


class TaskStatusEvent(Base):
    __tablename__ = "task_status_events"
    __table_args__ = (
        CheckConstraint(
            "status IN ('completed', 'missed', 'needs_follow_up')",
            name="ck_task_status_events_status",
        ),
        CheckConstraint(
            "(source = 'user' AND changed_by_user_id IS NOT NULL) OR "
            "(source = 'system' AND changed_by_user_id IS NULL)",
            name="ck_task_status_events_actor",
        ),
        Index("ix_task_status_events_task_time", "task_id", "changed_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("care_tasks.id"))
    changed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    source: Mapped[str] = mapped_column(String(8), server_default="user")
    status: Mapped[str] = mapped_column(String(16))
    changed_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utc_now)


class ServiceRequest(Base):
    __tablename__ = "service_requests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["care_recipient_id", "requester_user_id"],
            ["care_recipients.id", "care_recipients.owner_user_id"],
            name="fk_service_requests_recipient_owner",
        ),
        CheckConstraint("starts_at < ends_at", name="ck_service_requests_window"),
        CheckConstraint(
            "length(trim(need_description)) > 0", name="ck_service_requests_description"
        ),
        CheckConstraint(
            "status IN ('submitted', 'confirmed', 'in_progress', 'completed', "
            "'cancelled', 'rejected')", name="ck_service_requests_status",
        ),
        Index("ix_service_requests_caregiver_window", "caregiver_id", "starts_at", "ends_at"),
        Index("ix_service_requests_requester_recipient", "requester_user_id", "care_recipient_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    care_recipient_id: Mapped[int]
    requester_user_id: Mapped[int]
    caregiver_id: Mapped[int] = mapped_column(ForeignKey("caregivers.id"))
    need_description: Mapped[str] = mapped_column(Text)
    approximate_area: Mapped[str | None] = mapped_column(String(120))
    starts_at: Mapped[datetime] = mapped_column(UtcDateTime())
    ends_at: Mapped[datetime] = mapped_column(UtcDateTime())
    status: Mapped[str] = mapped_column(String(16), server_default="submitted")
    submitted_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utc_now)


class DailyReport(Base):
    __tablename__ = "daily_reports"
    __table_args__ = (
        Index("ix_daily_reports_request_time", "service_request_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_request_id: Mapped[int] = mapped_column(ForeignKey("service_requests.id"))
    author_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    task_summary: Mapped[str] = mapped_column(Text)
    observations: Mapped[str | None] = mapped_column(Text)
    follow_up: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utc_now)


class SecurityAuditLog(Base):
    __tablename__ = "security_audit_logs"
    __table_args__ = (
        Index("ix_security_audit_logs_user_time", "user_id", "occurred_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    event_type: Mapped[str] = mapped_column(String(60))
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utc_now)
