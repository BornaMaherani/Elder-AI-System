from datetime import datetime
from typing import Dict, List, Optional, Sequence
from sqlalchemy import and_, exists, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.domain import (
    BOOKING_STATUSES,
    CaregiverProfile,
    CareRecipient,
    DailyReport,
    DailyTask,
    Review,
    ServiceRequest,
    ServiceRequestStatus,
    TaskPriority,
    TaskStatus,
    User,
    UserRole,
)
from app.repositories.user_repo import DuplicateUsername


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
        return self.get_caregiver_profile_by_user(profile.user_id) or profile

    def save_caregiver_profile(
        self, profile: CaregiverProfile, user: Optional[User] = None
    ) -> CaregiverProfile:
        if user is not None:
            self.db.add(user)
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(profile)
        return self.get_caregiver_profile_by_user(profile.user_id) or profile

    def create_caregiver_with_account(
        self,
        *,
        username: str,
        password_hash: str,
        full_name: str,
        phone: Optional[str],
        skills: str,
        experience_years: int,
        approx_zone: str,
        available_slots: str,
        is_active: bool = True,
    ) -> CaregiverProfile:
        user = User(
            username=username,
            password_hash=password_hash,
            role=UserRole.CAREGIVER,
            full_name=full_name,
            phone=phone,
        )
        self.db.add(user)
        try:
            self.db.flush()
            profile = CaregiverProfile(
                user_id=user.id,
                skills=skills,
                experience_years=experience_years,
                approx_zone=approx_zone,
                available_slots=available_slots,
                booked_slots="",
                is_active=is_active,
            )
            self.db.add(profile)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            error = str(exc.orig).lower()
            if "username" in error or "ix_users_username" in error or "users.username" in error:
                raise DuplicateUsername from exc
            raise
        return self.get_caregiver_profile_by_user(user.id) or profile

    def get_caregiver_profile_by_user(self, user_id: int) -> Optional[CaregiverProfile]:
        return self.db.scalar(
            select(CaregiverProfile)
            .options(joinedload(CaregiverProfile.user))
            .where(CaregiverProfile.user_id == user_id)
        )

    def list_all_caregivers(self) -> List[CaregiverProfile]:
        return list(
            self.db.scalars(
                select(CaregiverProfile)
                .options(joinedload(CaregiverProfile.user))
                .order_by(CaregiverProfile.user_id.asc())
            ).all()
        )

    def list_caregivers(
        self,
        *,
        is_active: Optional[bool] = None,
        min_experience: Optional[int] = None,
        starts_at: Optional[datetime] = None,
        ends_at: Optional[datetime] = None,
    ) -> List[CaregiverProfile]:
        stmt = (
            select(CaregiverProfile)
            .join(User, CaregiverProfile.user_id == User.id)
            .options(joinedload(CaregiverProfile.user))
            .where(User.role == UserRole.CAREGIVER)
        )
        if is_active is not None:
            stmt = stmt.where(CaregiverProfile.is_active.is_(is_active))
        if min_experience is not None:
            stmt = stmt.where(CaregiverProfile.experience_years >= min_experience)
        if starts_at is not None and ends_at is not None:
            overlapping = exists(
                select(ServiceRequest.id).where(
                    ServiceRequest.caregiver_user_id == CaregiverProfile.user_id,
                    ServiceRequest.status.in_(BOOKING_STATUSES),
                    ServiceRequest.starts_at.is_not(None),
                    ServiceRequest.ends_at.is_not(None),
                    ServiceRequest.starts_at < ends_at,
                    ServiceRequest.ends_at > starts_at,
                )
            )
            stmt = stmt.where(~overlapping)
        return list(
            self.db.scalars(
                stmt.order_by(CaregiverProfile.experience_years.desc(), CaregiverProfile.user_id.asc())
            ).all()
        )

    def get_booked_slots_for_caregivers(self, caregiver_user_ids: Sequence[int]) -> Dict[int, List[str]]:
        if not caregiver_user_ids:
            return {}
        rows = self.db.execute(
            select(ServiceRequest.caregiver_user_id, ServiceRequest.scheduled_slot)
            .where(
                ServiceRequest.caregiver_user_id.in_(caregiver_user_ids),
                ServiceRequest.status.in_(BOOKING_STATUSES),
            )
            .order_by(ServiceRequest.id.asc())
        ).all()
        result: Dict[int, List[str]] = {cid: [] for cid in caregiver_user_ids}
        for caregiver_id, slot in rows:
            result[caregiver_id].append(slot)
        return result

    @staticmethod
    def _service_request_query():
        return select(ServiceRequest).options(
            joinedload(ServiceRequest.recipient),
            joinedload(ServiceRequest.family_user),
            joinedload(ServiceRequest.caregiver_user).joinedload(User.caregiver_profile),
        )

    def create_service_request(self, req: ServiceRequest) -> ServiceRequest:
        self.db.add(req)
        self.db.commit()
        self.db.refresh(req)
        return self.get_service_request(req.id) or req

    def get_service_request(
        self, request_id: int, *, for_update: bool = False
    ) -> Optional[ServiceRequest]:
        stmt = self._service_request_query().where(ServiceRequest.id == request_id)
        if for_update:
            if self.db.get_bind().dialect.name == "sqlite":
                self.db.execute(
                    update(ServiceRequest)
                    .where(ServiceRequest.id == request_id)
                    .values(scheduled_slot=ServiceRequest.scheduled_slot)
                    .execution_options(synchronize_session=False)
                )
            else:
                stmt = stmt.with_for_update(of=ServiceRequest)
            stmt = stmt.execution_options(populate_existing=True)
        return self.db.scalar(stmt)

    def list_service_requests(
        self,
        *,
        family_user_id: Optional[int] = None,
        caregiver_user_id: Optional[int] = None,
        recipient_id: Optional[int] = None,
        statuses: Optional[Sequence[ServiceRequestStatus]] = None,
        order_chronological: bool = False,
    ) -> List[ServiceRequest]:
        stmt = self._service_request_query()
        if family_user_id is not None:
            stmt = stmt.where(ServiceRequest.family_user_id == family_user_id)
        if caregiver_user_id is not None:
            stmt = stmt.where(ServiceRequest.caregiver_user_id == caregiver_user_id)
        if recipient_id is not None:
            stmt = stmt.where(ServiceRequest.recipient_id == recipient_id)
        if statuses is not None:
            stmt = stmt.where(ServiceRequest.status.in_(statuses))
        if order_chronological:
            stmt = stmt.order_by(
                ServiceRequest.starts_at.is_(None).asc(),
                ServiceRequest.starts_at.asc(),
                ServiceRequest.created_at.asc(),
                ServiceRequest.id.asc(),
            )
        else:
            stmt = stmt.order_by(ServiceRequest.created_at.desc(), ServiceRequest.id.desc())
        return list(self.db.scalars(stmt).all())

    def is_slot_booked(
        self,
        caregiver_user_id: int,
        scheduled_slot: str,
        starts_at: Optional[datetime],
        ends_at: Optional[datetime],
        *,
        exclude_request_id: Optional[int] = None,
    ) -> bool:
        conflicts = func.lower(ServiceRequest.scheduled_slot) == scheduled_slot.lower()
        if starts_at is not None and ends_at is not None:
            conflicts = or_(
                conflicts,
                and_(
                    ServiceRequest.starts_at.is_not(None),
                    ServiceRequest.ends_at.is_not(None),
                    ServiceRequest.starts_at < ends_at,
                    ServiceRequest.ends_at > starts_at,
                ),
            )
        stmt = select(ServiceRequest.id).where(
            ServiceRequest.caregiver_user_id == caregiver_user_id,
            ServiceRequest.status.in_(BOOKING_STATUSES),
            conflicts,
        )
        if exclude_request_id is not None:
            stmt = stmt.where(ServiceRequest.id != exclude_request_id)
        return self.db.scalar(stmt.limit(1)) is not None

    def save_service_request(self, req: ServiceRequest) -> ServiceRequest:
        if self.db.get_bind().dialect.name == "sqlite":
            self.db.execute(
                update(CaregiverProfile)
                .where(CaregiverProfile.user_id == req.caregiver_user_id)
                .values(booked_slots=CaregiverProfile.booked_slots)
                .execution_options(synchronize_session=False)
            )
            profile = self.db.scalar(
                select(CaregiverProfile).where(CaregiverProfile.user_id == req.caregiver_user_id)
            )
        else:
            profile = self.db.scalar(
                select(CaregiverProfile)
                .where(CaregiverProfile.user_id == req.caregiver_user_id)
                .with_for_update()
            )
        if req.status in BOOKING_STATUSES and self.is_slot_booked(
            req.caregiver_user_id,
            req.scheduled_slot,
            req.starts_at,
            req.ends_at,
            exclude_request_id=req.id,
        ):
            self.db.rollback()
            raise BookingConflict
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
        return self.get_service_request(req.id) or req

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
