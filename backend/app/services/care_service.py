from datetime import datetime, timezone
from typing import Any, Dict
from fastapi import HTTPException, status

from app.models.domain import (
    CareContact,
    CaregiverProfile,
    CareRecipient,
    DailyReport,
    DailyTask,
    Review,
    ServiceRequest,
    ServiceRequestStatus,
    TaskStatus,
    User,
    UserRole,
)
from app.repositories.care_repo import BookingConflict, CareRepository
from app.schemas.care import (
    CareContactCreate,
    CareContactUpdate,
    CaregiverProfileUpsert,
    CareRecipientCreate,
    CareRecipientUpdate,
    DailyReportCreate,
    DailyTaskCreate,
    DailyTaskReport,
    DailyTaskResponse,
    DailyTaskUpdate,
    DailyTaskWriteResponse,
    ReviewCreate,
    ServiceRequestCreate,
    TaskSchedulingWarning,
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
            **data.model_dump(exclude={"contacts", "emergency_contacts"}),
        )
        recipient.contacts = [CareContact(**contact.model_dump()) for contact in data.contact_entries()]
        return self._save_contacts(recipient, data.emergency_contacts)

    def list_care_recipients(self, family_user: User) -> list[CareRecipient]:
        return self.care_repo.list_recipients_for_family(family_user.id)

    def update_care_recipient(
        self, family_user: User, recipient_id: int, data: CareRecipientUpdate,
    ) -> CareRecipient:
        recipient = self._lock_owned_contacts(family_user, recipient_id)
        if data.model_fields_set & {"contacts", "emergency_contacts"}:
            recipient.contacts = [
                CareContact(**contact.model_dump()) for contact in data.contact_entries()
            ]
        if not recipient.contacts:
            raise HTTPException(422, "حداقل یک شماره تماس معتبر فرد مسئول لازم است.")
        values = data.model_dump(exclude_unset=True, exclude={"contacts", "emergency_contacts"})
        for field, value in values.items():
            setattr(recipient, field, value)
        if data.model_fields_set & {"contacts", "emergency_contacts"}:
            return self._save_contacts(recipient, data.emergency_contacts)
        return self.care_repo.save_recipient(recipient)

    def list_contacts(self, family_user: User, recipient_id: int) -> list[CareContact]:
        return self.get_recipient_for_family(family_user, recipient_id).contacts

    def add_contact(
        self, family_user: User, recipient_id: int, data: CareContactCreate,
    ) -> CareContact:
        recipient = self._lock_owned_contacts(family_user, recipient_id)
        contact = CareContact(**data.model_dump())
        recipient.contacts.append(contact)
        self._save_contacts(recipient)
        return contact

    def update_contact(
        self, family_user: User, recipient_id: int, contact_id: int, data: CareContactUpdate,
    ) -> CareContact:
        recipient = self._lock_owned_contacts(family_user, recipient_id)
        contact = self._find_contact(recipient, contact_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(contact, field, value)
        self._save_contacts(recipient)
        return contact

    def remove_contact(self, family_user: User, recipient_id: int, contact_id: int) -> None:
        recipient = self._lock_owned_contacts(family_user, recipient_id)
        contact = self._find_contact(recipient, contact_id)
        if len(recipient.contacts) == 1:
            raise HTTPException(409, "حذف آخرین شماره تماس معتبر مجاز نیست.")
        recipient.contacts.remove(contact)
        self._save_contacts(recipient)

    def _lock_owned_contacts(self, family_user: User, recipient_id: int) -> CareRecipient:
        recipient = self.get_recipient_for_family(family_user, recipient_id)
        self.care_repo.lock_recipient_contacts(recipient)
        return recipient

    @staticmethod
    def _find_contact(recipient: CareRecipient, contact_id: int) -> CareContact:
        contact = next((contact for contact in recipient.contacts if contact.id == contact_id), None)
        if contact is None:
            raise HTTPException(404, "مخاطب یافت نشد.")
        return contact

    def _save_contacts(self, recipient: CareRecipient, legacy_text: str | None = None) -> CareRecipient:
        recipient.emergency_contacts = legacy_text or ", ".join(
            f"{contact.full_name}: {contact.phone}" if contact.full_name else contact.phone
            for contact in recipient.contacts
        )
        return self.care_repo.save_recipient(recipient)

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

    def get_recipient_for_caregiver(self, actor: User, recipient_id: int) -> CareRecipient:
        recipient = self.care_repo.get_recipient(recipient_id)
        if recipient is None:
            raise HTTPException(404, "پرونده سالمند یافت نشد.")
        if actor.role != UserRole.CAREGIVER or not self.care_repo.has_caregiver_assignment(
            recipient.id, actor.id,
        ):
            raise HTTPException(403, "این پرونده به شما تخصیص نیافته است.")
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

    def create_task(self, actor: User, data: DailyTaskCreate) -> DailyTaskWriteResponse:
        if actor.role == UserRole.FAMILY:
            recipient = self.get_recipient_for_family(actor, data.recipient_id)
        else:
            if data.task_type != "medication" or data.assigned_caregiver_id != actor.id:
                raise HTTPException(403, "مراقب فقط می‌تواند یادآوری داروی تخصیص‌یافته به خودش را ثبت کند.")
            recipient = self.get_recipient_for_caregiver(actor, data.recipient_id)
        self._validate_task_assignee(recipient, data.assigned_caregiver_id)
        values = data.model_dump()
        values["medication_name"] = self._medication_name(data.task_type, data.medication_name, data.title)
        task = self.care_repo.create_task(DailyTask(**values, status=TaskStatus.PENDING))
        return self._task_write_response(task)

    def get_task(self, actor: User, task_id: int, *, for_update: bool = False) -> DailyTask:
        task = self.care_repo.get_task(task_id, for_update=for_update)
        if task is None:
            raise HTTPException(404, "وظیفه یافت نشد.")
        if actor.role == UserRole.FAMILY:
            self.get_recipient_for_family(actor, task.recipient_id)
        elif (
            actor.role != UserRole.CAREGIVER or actor.id != task.assigned_caregiver_id
            or not self.care_repo.has_caregiver_assignment(
                task.recipient_id, actor.id, include_completed=True,
            )
        ):
            raise HTTPException(403, "به این وظیفه دسترسی ندارید.")
        return task

    def update_task(
        self, actor: User, task_id: int, data: DailyTaskUpdate,
    ) -> DailyTaskWriteResponse:
        task = self.get_task(actor, task_id, for_update=True)
        values = data.model_dump(exclude_unset=True)
        task_type = values.get("task_type", task.task_type)
        if actor.role == UserRole.CAREGIVER:
            if task.task_type != "medication" or task_type != "medication":
                raise HTTPException(403, "مراقب فقط مجاز به ویرایش یادآوری دارو است.")
            if values.get("assigned_caregiver_id", actor.id) != actor.id:
                raise HTTPException(403, "تغییر فرد مسئول در اختیار خانواده است.")
            self.get_recipient_for_caregiver(actor, task.recipient_id)
        if "assigned_caregiver_id" in values:
            self._validate_task_assignee(task.recipient, values["assigned_caregiver_id"])
        medication = values.get("medication_name", task.medication_name)
        if task_type != "medication" and "medication_name" not in values:
            medication = None
        values["medication_name"] = self._medication_name(
            task_type, medication, values.get("title", task.title),
        )
        for field, value in values.items():
            setattr(task, field, value)
        return self._task_write_response(self.care_repo.save_task(task))

    def _validate_task_assignee(self, recipient: CareRecipient, user_id: int) -> None:
        user = self.care_repo.get_responsible_user(user_id)
        if user is None:
            raise HTTPException(404, "فرد مسئول یافت نشد.")
        if user.role == UserRole.FAMILY and user.id == recipient.family_user_id:
            return
        if user.role == UserRole.CAREGIVER and self.care_repo.has_caregiver_assignment(recipient.id, user.id):
            return
        raise HTTPException(403, "فرد مسئول به این پرونده تخصیص نیافته است.")

    @staticmethod
    def _medication_name(task_type: str, medication_name: str | None, title: str) -> str | None:
        if task_type == "medication":
            # Existing clients used the task title for the name of the recorded medication.
            return medication_name or title
        if medication_name is not None:
            raise HTTPException(422, "نام دارو فقط برای یادآوری دارو قابل ثبت است.")
        return None

    def _task_write_response(self, task: DailyTask) -> DailyTaskWriteResponse:
        result = DailyTaskWriteResponse.model_validate(task)
        if self.care_repo.has_task_time_conflict(task):
            result.scheduling_warning = TaskSchedulingWarning()
        return result

    def list_recipient_tasks(self, actor: User, recipient_id: int, **filters) -> list[DailyTask]:
        responsible_id = None
        if actor.role == UserRole.FAMILY:
            self.get_recipient_for_family(actor, recipient_id)
        else:
            self.get_recipient_for_caregiver(actor, recipient_id)
            responsible_id = actor.id
        return self.care_repo.list_tasks(
            recipient_id=recipient_id, responsible_id=responsible_id, **filters,
        )

    def list_assigned_tasks(self, actor: User, **filters) -> list[DailyTask]:
        if actor.role == UserRole.FAMILY:
            return self.care_repo.list_tasks(
                responsible_id=actor.id, family_owner_id=actor.id, **filters,
            )
        return self.care_repo.list_tasks(
            responsible_id=actor.id, caregiver_id=actor.id, **filters,
        )

    def get_task_report(self, actor: User, recipient_id: int, **filters) -> DailyTaskReport:
        tasks = self.list_recipient_tasks(actor, recipient_id, **filters)
        counts = dict.fromkeys(TaskStatus, 0)
        for task in tasks:
            counts[task.status] += 1
        return DailyTaskReport(
            total=len(tasks),
            completed=counts[TaskStatus.COMPLETED],
            not_completed=counts[TaskStatus.PENDING] + counts[TaskStatus.MISSED],
            pending=counts[TaskStatus.PENDING],
            missed=counts[TaskStatus.MISSED],
            needs_follow_up=counts[TaskStatus.NEEDS_FOLLOW_UP],
            items=[DailyTaskResponse.model_validate(task) for task in tasks],
        )

    def update_task_status(self, actor: User, task_id: int, new_status: TaskStatus) -> DailyTask:
        task = self.get_task(actor, task_id, for_update=True)
        now = datetime.now(timezone.utc)
        if now < task.due_time:
            raise HTTPException(409, "وضعیت اجرا از زمان مقرر وظیفه قابل ثبت است.")
        task.status = new_status
        task.last_updated_by_id = actor.id
        task.last_updated_at = now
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
