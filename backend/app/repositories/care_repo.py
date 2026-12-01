from datetime import datetime
from typing import List, Optional
from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.domain import (
    BOOKING_STATUSES,
    CaregiverProfile,
    CareRecipient,
    DailyReport,
    DailyTask,
    Review,
    ServiceRequest,
    TaskPriority,
    TaskStatus,
    ServiceRequestStatus,
    User,
)


class BookingConflict(Exception):
    pass


class CareRepository:
    def __init__(self, db: Session):
        self.db = db

    def save_recipient(self, recipient: CareRecipient) -> CareRecipient:
        self.db.add(recipient)
        self.db.commit()
        self.db.refresh(recipient)
        return recipient

    def get_recipient(self, recipient_id: int) -> Optional[CareRecipient]:
        return self.db.scalar(select(CareRecipient).where(CareRecipient.id == recipient_id))

    def list_recipients_for_family(self, family_user_id: int) -> List[CareRecipient]:
        return list(
            self.db.scalars(
                select(CareRecipient).where(CareRecipient.family_user_id == family_user_id)
                .options(selectinload(CareRecipient.contacts))
                .order_by(CareRecipient.id)
            ).all()
        )

    def lock_recipient_contacts(self, recipient: CareRecipient) -> None:
        if self.db.get_bind().dialect.name == "sqlite":
            # Acquire the write lock before counting or replacing contact rows.
            self.db.execute(
                update(CareRecipient).where(CareRecipient.id == recipient.id)
                .values(emergency_contacts=CareRecipient.emergency_contacts)
                .execution_options(synchronize_session=False)
            )
        else:
            self.db.execute(
                select(CareRecipient.id).where(CareRecipient.id == recipient.id).with_for_update()
            )
        self.db.refresh(recipient, ["contacts"])

    @staticmethod
    def _caregiver_assignments(recipient_id, caregiver_id, *, include_completed: bool):
        statuses = BOOKING_STATUSES if include_completed else (
            ServiceRequestStatus.CONFIRMED, ServiceRequestStatus.IN_PROGRESS,
        )
        return select(ServiceRequest.id).where(
            ServiceRequest.recipient_id == recipient_id,
            ServiceRequest.caregiver_user_id == caregiver_id,
            ServiceRequest.status.in_(statuses),
        )

    def has_caregiver_assignment(
        self, recipient_id: int, caregiver_id: int, *, include_completed: bool = False,
    ) -> bool:
        statement = self._caregiver_assignments(
            recipient_id, caregiver_id, include_completed=include_completed,
        )
        return self.db.scalar(statement.limit(1)) is not None

    def get_responsible_user(self, user_id: int) -> Optional[User]:
        return self.db.get(User, user_id)

    def upsert_caregiver_profile(self, profile: CaregiverProfile) -> CaregiverProfile:
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(profile)
        return profile

    def get_caregiver_profile_by_user(self, user_id: int) -> Optional[CaregiverProfile]:
        return self.db.scalar(select(CaregiverProfile).where(CaregiverProfile.user_id == user_id))

    def list_all_caregivers(self) -> List[CaregiverProfile]:
        return list(self.db.scalars(select(CaregiverProfile)).all())

    def create_service_request(self, req: ServiceRequest) -> ServiceRequest:
        self.db.add(req)
        self.db.commit()
        self.db.refresh(req)
        return req

    def get_service_request(self, request_id: int) -> Optional[ServiceRequest]:
        return self.db.scalar(select(ServiceRequest).where(ServiceRequest.id == request_id))

    def list_service_requests(self) -> List[ServiceRequest]:
        return list(self.db.scalars(select(ServiceRequest)).all())

    def is_slot_booked(
        self, caregiver_user_id: int, scheduled_slot: str,
        starts_at: Optional[datetime], ends_at: Optional[datetime],
    ) -> bool:
        conflicts = ServiceRequest.scheduled_slot == scheduled_slot
        if starts_at is not None and ends_at is not None:
            conflicts = or_(
                conflicts,
                and_(ServiceRequest.starts_at < ends_at, ServiceRequest.ends_at > starts_at),
            )
        return self.db.scalar(
            select(ServiceRequest.id).where(
                ServiceRequest.caregiver_user_id == caregiver_user_id,
                ServiceRequest.status.in_(BOOKING_STATUSES),
                conflicts,
            ).limit(1)
        ) is not None

    def save_service_request(self, req: ServiceRequest) -> ServiceRequest:
        profile = self.db.scalar(
            select(CaregiverProfile)
            .where(CaregiverProfile.user_id == req.caregiver_user_id)
            .with_for_update()
        )
        self.db.add(req)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            error = str(exc.orig)
            if any(marker in error for marker in (
                "uq_service_requests_booked_slot",
                "ex_service_requests_caregiver_window",
                "service_requests.caregiver_user_id, service_requests.scheduled_slot",
                "Overlapping caregiver bookings",
            )):
                raise BookingConflict from exc
            raise
        if profile is not None:
            active_slots = self.db.scalars(
                select(ServiceRequest.scheduled_slot)
                .where(
                    ServiceRequest.caregiver_user_id == req.caregiver_user_id,
                    ServiceRequest.status.in_(BOOKING_STATUSES),
                )
                .order_by(ServiceRequest.id)
            )
            profile.booked_slots = ",".join(active_slots)
        self.db.commit()
        self.db.refresh(req)
        return req

    def create_task(self, task: DailyTask) -> DailyTask:
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)
        return task

    def get_task(self, task_id: int, *, for_update: bool = False) -> Optional[DailyTask]:
        statement = select(DailyTask).where(DailyTask.id == task_id)
        if for_update:
            if self.db.get_bind().dialect.name == "sqlite":
                self.db.execute(
                    update(DailyTask).where(DailyTask.id == task_id).values(title=DailyTask.title)
                    .execution_options(synchronize_session=False)
                )
            statement = statement.with_for_update().execution_options(populate_existing=True)
        return self.db.scalar(statement)

    def list_tasks(
        self, *, recipient_id: int | None = None, responsible_id: int | None = None,
        family_owner_id: int | None = None, caregiver_id: int | None = None,
        start: datetime | None = None, end: datetime | None = None,
        execution_status: TaskStatus | None = None,
    ) -> list[DailyTask]:
        statement = select(DailyTask)
        if recipient_id is not None:
            statement = statement.where(DailyTask.recipient_id == recipient_id)
        if responsible_id is not None:
            statement = statement.where(DailyTask.assigned_caregiver_id == responsible_id)
        if family_owner_id is not None:
            statement = statement.join(CareRecipient).where(CareRecipient.family_user_id == family_owner_id)
        if caregiver_id is not None:
            assignment = self._caregiver_assignments(
                DailyTask.recipient_id, caregiver_id, include_completed=True,
            )
            statement = statement.where(assignment.exists())
        if start is not None:
            statement = statement.where(DailyTask.due_time >= start)
        if end is not None:
            statement = statement.where(DailyTask.due_time < end)
        if execution_status is not None:
            statement = statement.where(DailyTask.status == execution_status)
        return list(self.db.scalars(statement.order_by(DailyTask.due_time, DailyTask.id)))

    def has_task_time_conflict(self, task: DailyTask) -> bool:
        return self.db.scalar(
            select(DailyTask.id).where(
                DailyTask.assigned_caregiver_id == task.assigned_caregiver_id,
                DailyTask.due_time == task.due_time,
                DailyTask.id != task.id,
            ).limit(1)
        ) is not None

    def save_task(self, task: DailyTask) -> DailyTask:
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)
        return task

    def find_overdue_important_tasks(self, cutoff_time: datetime) -> List[DailyTask]:
        stmt = select(DailyTask).where(
            DailyTask.priority == TaskPriority.IMPORTANT,
            DailyTask.status.in_([TaskStatus.PENDING, TaskStatus.MISSED]),
            DailyTask.due_time <= cutoff_time,
            DailyTask.delay_alert_sent.is_(False),
        )
        return list(self.db.scalars(stmt).all())

    def create_report(self, report: DailyReport) -> DailyReport:
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report

    def list_reports_for_recipient(self, recipient_id: int) -> List[DailyReport]:
        stmt = (
            select(DailyReport)
            .where(DailyReport.recipient_id == recipient_id)
            .order_by(DailyReport.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def create_review(self, review: Review) -> Review:
        self.db.add(review)
        self.db.commit()
        self.db.refresh(review)
        return review

    def get_review_by_request(self, request_id: int) -> Optional[Review]:
        return self.db.scalar(select(Review).where(Review.service_request_id == request_id))

    def list_all_reviews(self) -> List[Review]:
        return list(self.db.scalars(select(Review)).all())
