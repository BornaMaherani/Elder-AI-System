from datetime import datetime
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import (
    CaregiverProfile,
    CareRecipient,
    DailyReport,
    DailyTask,
    Review,
    ServiceRequest,
    TaskPriority,
    TaskStatus,
)


class CareRepository:
    def __init__(self, db: Session):
        self.db = db

    def create_recipient(self, recipient: CareRecipient) -> CareRecipient:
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
            ).all()
        )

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

    def save_service_request(self, req: ServiceRequest) -> ServiceRequest:
        self.db.add(req)
        self.db.commit()
        self.db.refresh(req)
        return req

    def create_task(self, task: DailyTask) -> DailyTask:
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)
        return task

    def get_task(self, task_id: int) -> Optional[DailyTask]:
        return self.db.scalar(select(DailyTask).where(DailyTask.id == task_id))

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
