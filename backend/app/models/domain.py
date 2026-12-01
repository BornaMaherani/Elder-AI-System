import enum
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Enum, ForeignKey, Index, Integer, String, Text, text, true
from sqlalchemy.orm import relationship

from app.db.database import Base, UtcDateTime


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserRole(str, enum.Enum):
    FAMILY = "family"
    CAREGIVER = "caregiver"
    CENTER_MANAGER = "center_manager"


class ServiceRequestStatus(str, enum.Enum):
    SUBMITTED = "Submitted"
    CONFIRMED = "Confirmed"
    IN_PROGRESS = "In Progress"
    COMPLETED = "Completed"
    REJECTED = "Rejected"
    CANCELLED = "Cancelled"


BOOKING_STATUSES = (
    ServiceRequestStatus.CONFIRMED,
    ServiceRequestStatus.IN_PROGRESS,
    ServiceRequestStatus.COMPLETED,
)


class TaskPriority(str, enum.Enum):
    NORMAL = "Normal"
    IMPORTANT = "Important"


class TaskStatus(str, enum.Enum):
    PENDING = "Pending"
    COMPLETED = "Completed"
    MISSED = "Missed"
    NEEDS_FOLLOW_UP = "Needs Follow-up"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(Enum(UserRole), nullable=False)
    full_name = Column(String(120), nullable=False)
    phone = Column(String(32), nullable=True)

    failed_login_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    care_recipients = relationship("CareRecipient", back_populates="family_user")
    caregiver_profile = relationship("CaregiverProfile", back_populates="user", uselist=False)


class CareRecipient(Base):
    __tablename__ = "care_recipients"
    __table_args__ = (Index("uq_care_recipient_owner", "id", "family_user_id", unique=True),)

    id = Column(Integer, primary_key=True, index=True)
    family_user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    full_name = Column(String(120), nullable=False)
    age = Column(Integer, nullable=False)
    care_needs = Column(Text, nullable=True)
    daily_routine = Column(Text, nullable=True)
    required_activities = Column(Text, nullable=True)
    emergency_contacts = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    family_user = relationship("User", back_populates="care_recipients")
    tasks = relationship("DailyTask", back_populates="recipient")
    reports = relationship("DailyReport", back_populates="recipient")
    contacts = relationship(
        "CareContact", order_by="CareContact.id", cascade="all, delete-orphan"
    )


class CareContact(Base):
    __tablename__ = "care_contacts"
    __table_args__ = (
        CheckConstraint("length(phone) BETWEEN 8 AND 16", name="ck_care_contacts_phone_length"),
        CheckConstraint(
            "contact_type IN ('responsible', 'emergency')", name="ck_care_contacts_type"
        ),
    )

    id = Column(Integer, primary_key=True)
    recipient_id = Column(Integer, ForeignKey("care_recipients.id"), nullable=False, index=True)
    full_name = Column(String(120), nullable=True)
    phone = Column(String(16), nullable=False)
    relationship_to_recipient = Column(String(80), nullable=True)
    contact_type = Column(String(12), nullable=False)


class CaregiverProfile(Base):
    __tablename__ = "caregiver_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    skills = Column(Text, nullable=False)
    experience_years = Column(Integer, default=0, nullable=False)
    approx_zone = Column(String(100), nullable=False)
    available_slots = Column(Text, nullable=False)
    booked_slots = Column(Text, default="", nullable=False)
    is_active = Column(Boolean, default=True, server_default=true(), nullable=False)

    user = relationship("User", back_populates="caregiver_profile")


class ServiceRequest(Base):
    __tablename__ = "service_requests"
    __table_args__ = (
        Index("ix_service_requests_family_status", "family_user_id", "status", "id"),
        Index("ix_service_requests_caregiver_status", "caregiver_user_id", "status", "id"),
        Index("ix_service_requests_recipient", "recipient_id", "id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    recipient_id = Column(Integer, ForeignKey("care_recipients.id"), nullable=False)
    family_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    caregiver_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    scheduled_slot = Column(String(100), nullable=False)
    starts_at = Column(UtcDateTime(), nullable=True)
    ends_at = Column(UtcDateTime(), nullable=True)
    notes = Column(Text, nullable=True)
    status = Column(Enum(ServiceRequestStatus), default=ServiceRequestStatus.SUBMITTED, nullable=False)
    status_reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    recipient = relationship("CareRecipient")
    family_user = relationship("User", foreign_keys=[family_user_id])
    caregiver_user = relationship("User", foreign_keys=[caregiver_user_id])


_booked_statuses = text("status IN ('CONFIRMED', 'IN_PROGRESS', 'COMPLETED')")
Index(
    "uq_service_requests_booked_slot",
    ServiceRequest.caregiver_user_id,
    ServiceRequest.scheduled_slot,
    unique=True,
    sqlite_where=_booked_statuses,
    postgresql_where=_booked_statuses,
)


class DailyTask(Base):
    __tablename__ = "daily_tasks"
    __table_args__ = (
        Index("ix_daily_tasks_recipient_due", "recipient_id", "due_time", "id"),
        Index("ix_daily_tasks_responsible_due", "assigned_caregiver_id", "due_time", "id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    recipient_id = Column(Integer, ForeignKey("care_recipients.id"), nullable=False)
    assigned_caregiver_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(160), nullable=False)
    task_type = Column(String(50), nullable=False)
    due_time = Column(UtcDateTime(), nullable=False)
    medication_name = Column(String(160), nullable=True)
    instructions = Column(Text, nullable=True)
    priority = Column(Enum(TaskPriority), default=TaskPriority.NORMAL, nullable=False)
    status = Column(Enum(TaskStatus), default=TaskStatus.PENDING, nullable=False)
    delay_alert_sent = Column(Boolean, default=False, nullable=False)

    last_updated_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    last_updated_at = Column(UtcDateTime(), nullable=True)

    recipient = relationship("CareRecipient", back_populates="tasks")


class TaskStatusEvent(Base):
    __tablename__ = "task_status_events"
    __table_args__ = (
        Index("ix_task_status_events_task_time", "task_id", "changed_at", "id"),
    )

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("daily_tasks.id"), nullable=False)
    status = Column(
        Enum(TaskStatus, native_enum=False, create_constraint=True, name="ck_task_event_status"),
        nullable=False,
    )
    changed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    changed_at = Column(UtcDateTime(), nullable=False)


class DailyReport(Base):
    __tablename__ = "daily_reports"

    id = Column(Integer, primary_key=True, index=True)
    recipient_id = Column(Integer, ForeignKey("care_recipients.id"), nullable=False)
    caregiver_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    report_text = Column(Text, nullable=False)
    observed_changes = Column(Text, nullable=True)
    needs_follow_up = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    recipient = relationship("CareRecipient", back_populates="reports")


class Review(Base):
    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True)
    service_request_id = Column(Integer, ForeignKey("service_requests.id"), unique=True, nullable=False)
    family_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    rating = Column(Integer, nullable=False)
    comment = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class SecurityAuditLog(Base):
    __tablename__ = "security_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), nullable=True)
    event_type = Column(String(64), nullable=False)
    details = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
