from datetime import datetime, timezone
from typing import Any, Dict
from fastapi import HTTPException, status

from app.models.domain import (
    CaregiverProfile,
    CareRecipient,
    DailyReport,
    DailyTask,
    Review,
    ServiceRequest,
    ServiceRequestStatus,
    TaskStatus,
    User,
)
from app.repositories.care_repo import BookingConflict, CareRepository
from app.schemas.care import (
    CaregiverProfileUpsert,
    CareRecipientCreate,
    DailyReportCreate,
    DailyTaskCreate,
    ReviewCreate,
    ServiceRequestCreate,
)
from app.services.adapters.ai_adapter import AIAdapter, MedicalSafetyViolation
from app.services.adapters.notification_adapter import NotificationAdapter


class CareCoordinationService:
    def __init__(
        self,
        care_repo: CareRepository,
        ai_adapter: AIAdapter,
        notif_adapter: NotificationAdapter,
    ):
        self.care_repo = care_repo
        self.ai_adapter = ai_adapter
        self.notif_adapter = notif_adapter

    def create_care_recipient(self, family_user: User, data: CareRecipientCreate) -> CareRecipient:
        recipient = CareRecipient(
            family_user_id=family_user.id,
            full_name=data.full_name,
            age=data.age,
            care_needs=data.care_needs,
            daily_routine=data.daily_routine,
            emergency_contacts=data.emergency_contacts,
        )
        return self.care_repo.create_recipient(recipient)

    def get_recipient_for_family(self, family_user: User, recipient_id: int) -> CareRecipient:
        recipient = self.care_repo.get_recipient(recipient_id)
        if not recipient:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="پرونده سالمند یافت نشد.")
        if recipient.family_user_id != family_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="شما مجوز دسترسی به پرونده این سالمند را ندارید.",
            )
        return recipient

    def match_caregivers(self, family_user: User, recipient_id: int, natural_need: str) -> Dict[str, Any]:
        self.get_recipient_for_family(family_user, recipient_id)
        caregivers = self.care_repo.list_all_caregivers()
        candidates = [
            {
                "caregiver_user_id": cg.user_id,
                "full_name": cg.user.full_name if cg.user else f"Caregiver #{cg.user_id}",
                "skills": cg.skills,
                "experience_years": cg.experience_years,
                "approx_zone": cg.approx_zone,
                "available_slots": cg.available_slots,
            }
            for cg in caregivers
        ]
        try:
            return self.ai_adapter.extract_and_rank_caregivers(natural_need, candidates)
        except MedicalSafetyViolation as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    def create_service_request(self, family_user: User, data: ServiceRequestCreate) -> ServiceRequest:
        self.get_recipient_for_family(family_user, data.recipient_id)
        cg_profile = self.care_repo.get_caregiver_profile_by_user(data.caregiver_user_id)
        if not cg_profile:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="مراقب انتخاب‌شده یافت نشد.")
        if self.care_repo.is_slot_booked(
            data.caregiver_user_id, data.scheduled_slot, data.starts_at, data.ends_at,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="این بازه زمانی در برنامه کاری مراقب قبلاً رزرو شده است (BR-09).",
            )
        req = ServiceRequest(
            recipient_id=data.recipient_id,
            family_user_id=family_user.id,
            caregiver_user_id=data.caregiver_user_id,
            scheduled_slot=data.scheduled_slot,
            starts_at=data.starts_at,
            ends_at=data.ends_at,
            notes=data.notes,
            status=ServiceRequestStatus.SUBMITTED,
        )
        created = self.care_repo.create_service_request(req)
        self.notif_adapter.send_alert(
            f"caregiver:{data.caregiver_user_id}",
            "درخواست خدمت جدید",
            f"درخواست جدید برای بازه {data.scheduled_slot} ثبت شد.",
        )
        return created

    def accept_service_request(self, caregiver_user: User, request_id: int) -> ServiceRequest:
        req = self.care_repo.get_service_request(request_id)
        if not req:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="درخواست یافت نشد.")
        if req.caregiver_user_id != caregiver_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="این درخواست متعلق به شما نیست.")
        if req.status != ServiceRequestStatus.SUBMITTED:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="وضعیت درخواست قابل تأیید نیست.")

        return self._save_service_status(req, ServiceRequestStatus.CONFIRMED)

    def update_service_status(
        self, caregiver_user: User, request_id: int, new_status: ServiceRequestStatus
    ) -> ServiceRequest:
        req = self.care_repo.get_service_request(request_id)
        if not req:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="درخواست یافت نشد.")
        if req.caregiver_user_id != caregiver_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="عدم مجوز تغییر وضعیت درخواست.")
        return self._save_service_status(req, new_status)

    def _save_service_status(
        self, req: ServiceRequest, new_status: ServiceRequestStatus,
    ) -> ServiceRequest:
        req.status = new_status
        try:
            return self.care_repo.save_service_request(req)
        except BookingConflict as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="این بازه زمانی در برنامه کاری مراقب قبلاً رزرو شده است (BR-09).",
            ) from exc

    def create_task(self, actor: User, data: DailyTaskCreate) -> DailyTask:
        if actor.role.value == "family":
            self.get_recipient_for_family(actor, data.recipient_id)
        elif actor.role.value == "caregiver" and data.task_type != "medication":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="مراقب صرفاً مجاز به ثبت یادآوری دارو است (BR-03).",
            )
        task = DailyTask(
            recipient_id=data.recipient_id,
            assigned_caregiver_id=data.assigned_caregiver_id,
            title=data.title,
            task_type=data.task_type,
            due_time=data.due_time,
            priority=data.priority,
        )
        return self.care_repo.create_task(task)

    def update_task_status(self, actor: User, task_id: int, new_status: TaskStatus) -> DailyTask:
        task = self.care_repo.get_task(task_id)
        if not task:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="وظیفه یافت نشد.")
        recipient = self.care_repo.get_recipient(task.recipient_id)
        is_assigned_cg = actor.id == task.assigned_caregiver_id
        is_owner_family = recipient is not None and actor.id == recipient.family_user_id
        if not (is_assigned_cg or is_owner_family):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="مجوز تغییر وضعیت وظیفه ندارید (BR-05).")

        task.status = new_status
        task.last_updated_by_id = actor.id
        task.last_updated_at = datetime.now(timezone.utc)
        return self.care_repo.save_task(task)

    def submit_daily_report(self, caregiver_user: User, data: DailyReportCreate) -> DailyReport:
        report = DailyReport(
            recipient_id=data.recipient_id,
            caregiver_user_id=caregiver_user.id,
            report_text=data.report_text,
            observed_changes=data.observed_changes,
            needs_follow_up=data.needs_follow_up,
        )
        return self.care_repo.create_report(report)

    def get_daily_summary(self, family_user: User, recipient_id: int) -> Dict[str, Any]:
        self.get_recipient_for_family(family_user, recipient_id)
        reports = self.care_repo.list_reports_for_recipient(recipient_id)
        raw_texts = [r.report_text for r in reports]
        summary = self.ai_adapter.summarize_daily_reports(raw_texts)
        return {
            "recipient_id": recipient_id,
            "ai_summary": summary,
            "raw_reports": [
                {
                    "id": r.id,
                    "report_text": r.report_text,
                    "observed_changes": r.observed_changes,
                    "needs_follow_up": r.needs_follow_up,
                    "created_at": r.created_at.isoformat(),
                }
                for r in reports
            ],
        }

    def create_review(self, family_user: User, data: ReviewCreate) -> Review:
        req = self.care_repo.get_service_request(data.service_request_id)
        if not req or req.family_user_id != family_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="درخواست خدمت معتبر نیست.")
        if req.status != ServiceRequestStatus.COMPLETED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ثبت امتیاز تنها پس از پایان خدمت (Completed) مجاز است (BR-12).",
            )
        if self.care_repo.get_review_by_request(req.id):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="برای این خدمت قبلاً نظر ثبت شده است.")
        review = Review(
            service_request_id=req.id,
            family_user_id=family_user.id,
            rating=data.rating,
            comment=data.comment,
        )
        return self.care_repo.create_review(review)

    def upsert_caregiver_profile(self, data: CaregiverProfileUpsert) -> CaregiverProfile:
        existing = self.care_repo.get_caregiver_profile_by_user(data.user_id)
        if existing:
            existing.skills = data.skills
            existing.experience_years = data.experience_years
            existing.approx_zone = data.approx_zone
            existing.available_slots = data.available_slots
            return self.care_repo.upsert_caregiver_profile(existing)

        profile = CaregiverProfile(
            user_id=data.user_id,
            skills=data.skills,
            experience_years=data.experience_years,
            approx_zone=data.approx_zone,
            available_slots=data.available_slots,
        )
        return self.care_repo.upsert_caregiver_profile(profile)

    def get_center_analytics(self) -> Dict[str, Any]:
        requests = self.care_repo.list_service_requests()
        reviews = self.care_repo.list_all_reviews()
        total = len(requests)
        completed = sum(1 for r in requests if r.status == ServiceRequestStatus.COMPLETED)
        cancelled = sum(1 for r in requests if r.status == ServiceRequestStatus.CANCELLED)
        avg_rating = round(sum(rv.rating for rv in reviews) / len(reviews), 2) if reviews else 0.0

        ai_analysis = self.ai_adapter.analyze_reviews([rv.comment for rv in reviews])
        return {
            "metrics": {
                "total_requests": total,
                "completed_requests": completed,
                "cancelled_requests": cancelled,
                "average_satisfaction": avg_rating,
            },
            "ai_feedback_summary": ai_analysis,
        }
