from datetime import datetime, timezone
from typing import Any, Dict, Optional
from fastapi import HTTPException, status

from app.core.security import hash_password
from app.models.domain import (
    BOOKING_STATUSES,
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
    utcnow,
)
from app.repositories.care_repo import BookingConflict, CareRepository
from app.repositories.user_repo import DuplicateUsername, UserRepository
from app.schemas.care import (
    CareContactCreate,
    CareContactUpdate,
    CaregiverAvailabilityUpdate,
    CaregiverManagerResponse,
    CaregiverProfileResponse,
    CaregiverProfileUpdate,
    CaregiverProfileUpsert,
    CaregiverRegisterRequest,
    CaregiverScheduleItem,
    CaregiverScheduleResponse,
    CaregiverSelfAvailabilityUpdate,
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
    ServiceRequestResponse,
    TaskSchedulingWarning,
    parse_csv_items,
)
from app.services.adapters.ai_adapter import AIAdapter, MedicalSafetyViolation
from app.services.adapters.notification_adapter import NotificationAdapter

_PERSIAN_NORMALIZE = str.maketrans({"ي": "ی", "ك": "ک"})

_CAREGIVER_ALLOWED_TRANSITIONS: dict[ServiceRequestStatus, set[ServiceRequestStatus]] = {
    ServiceRequestStatus.SUBMITTED: {
        ServiceRequestStatus.CONFIRMED,
        ServiceRequestStatus.REJECTED,
    },
    ServiceRequestStatus.CONFIRMED: {
        ServiceRequestStatus.IN_PROGRESS,
        ServiceRequestStatus.CANCELLED,
    },
    ServiceRequestStatus.IN_PROGRESS: {
        ServiceRequestStatus.COMPLETED,
        ServiceRequestStatus.CANCELLED,
    },
    ServiceRequestStatus.COMPLETED: set(),
    ServiceRequestStatus.REJECTED: set(),
    ServiceRequestStatus.CANCELLED: set(),
}


def _normalize_search(text: str) -> str:
    return " ".join(text.translate(_PERSIAN_NORMALIZE).casefold().strip().split())


def _ensure_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class CareCoordinationService:
    def __init__(
        self,
        care_repo: CareRepository,
        ai_adapter: AIAdapter,
        notif_adapter: NotificationAdapter,
        user_repo: Optional[UserRepository] = None,
    ):
        self.care_repo = care_repo
        self.ai_adapter = ai_adapter
        self.notif_adapter = notif_adapter
        self.user_repo = user_repo or UserRepository(care_repo.db)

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

    @staticmethod
    def _serialize_service_request(req: ServiceRequest) -> ServiceRequestResponse:
        caregiver_profile = req.caregiver_user.caregiver_profile if req.caregiver_user else None
        return ServiceRequestResponse(
            id=req.id,
            recipient_id=req.recipient_id,
            recipient_name=req.recipient.full_name if req.recipient else None,
            family_user_id=req.family_user_id,
            caregiver_user_id=req.caregiver_user_id,
            caregiver_name=req.caregiver_user.full_name if req.caregiver_user else None,
            caregiver_approx_zone=caregiver_profile.approx_zone if caregiver_profile else None,
            scheduled_slot=req.scheduled_slot,
            notes=req.notes,
            status=req.status,
            status_reason=req.status_reason,
            starts_at=_ensure_utc(req.starts_at),
            ends_at=_ensure_utc(req.ends_at),
            created_at=_ensure_utc(req.created_at),
            updated_at=_ensure_utc(req.updated_at),
        )

    @staticmethod
    def _dedupe_slots(slots: list[str]) -> list[str]:
        seen: dict[str, str] = {}
        for slot in slots:
            cleaned = " ".join(slot.strip().split())
            if cleaned:
                seen.setdefault(_normalize_search(cleaned), cleaned)
        return list(seen.values())

    def _serialize_caregiver(
        self,
        profile: CaregiverProfile,
        booked_slots_override: Optional[list[str]] = None,
        *,
        include_manager_fields: bool = False,
    ) -> CaregiverProfileResponse | CaregiverManagerResponse:
        skill_list = parse_csv_items(profile.skills)
        available_slot_list = parse_csv_items(profile.available_slots)
        booked_slot_list = (
            self._dedupe_slots(booked_slots_override)
            if booked_slots_override is not None
            else parse_csv_items(profile.booked_slots)
        )
        booked_keys = {_normalize_search(slot) for slot in booked_slot_list}
        free_slot_list = [
            slot for slot in available_slot_list if _normalize_search(slot) not in booked_keys
        ]
        user = profile.user
        base = {
            "id": profile.id,
            "user_id": profile.user_id,
            "full_name": user.full_name if user else f"Caregiver #{profile.user_id}",
            "skills": profile.skills,
            "skill_list": skill_list,
            "experience_years": profile.experience_years,
            "approx_zone": profile.approx_zone,
            "available_slots": profile.available_slots,
            "available_slot_list": available_slot_list,
            "booked_slots": ", ".join(booked_slot_list),
            "booked_slot_list": booked_slot_list,
            "free_slot_list": free_slot_list,
            "is_active": bool(profile.is_active),
        }
        if include_manager_fields:
            return CaregiverManagerResponse(
                **base,
                username=user.username if user else "",
                phone=user.phone if user else None,
            )
        return CaregiverProfileResponse(**base)

    def match_caregivers(self, family_user: User, recipient_id: int, natural_need: str) -> Dict[str, Any]:
        self.get_recipient_for_family(family_user, recipient_id)
        caregivers = [cg for cg in self.care_repo.list_all_caregivers() if cg.is_active]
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

    def create_service_request(
        self, family_user: User, data: ServiceRequestCreate
    ) -> ServiceRequestResponse:
        self.get_recipient_for_family(family_user, data.recipient_id)
        cg_profile = self.care_repo.get_caregiver_profile_by_user(data.caregiver_user_id)
        if not cg_profile or not cg_profile.user or cg_profile.user.role != UserRole.CAREGIVER:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="مراقب انتخاب‌شده یافت نشد.")
        if not cg_profile.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="مراقب انتخاب‌شده در حال حاضر فعال نیست.",
            )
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
            f"درخواست جدید شماره {created.id} برای بازه {data.scheduled_slot} ثبت شد.",
        )
        self.notif_adapter.send_alert(
            "center:managers",
            "درخواست خدمت جدید",
            f"درخواست جدید شماره {created.id} برای مراقب {data.caregiver_user_id} ثبت شد.",
        )
        return self._serialize_service_request(created)

    def list_service_requests(
        self,
        actor: User,
        *,
        status_filter: Optional[ServiceRequestStatus] = None,
        recipient_id: Optional[int] = None,
        caregiver_user_id: Optional[int] = None,
        family_user_id: Optional[int] = None,
    ) -> list[ServiceRequestResponse]:
        if actor.role == UserRole.FAMILY:
            if family_user_id is not None and family_user_id != actor.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="شما فقط مجاز به مشاهده درخواست‌های خانواده خود هستید.",
                )
            if recipient_id is not None:
                self.get_recipient_for_family(actor, recipient_id)
            family_user_id = actor.id
        elif actor.role == UserRole.CAREGIVER:
            if caregiver_user_id is not None and caregiver_user_id != actor.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="شما فقط مجاز به مشاهده درخواست‌های تخصیص‌یافته به خود هستید.",
                )
            if family_user_id is not None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="فیلتر بر اساس خانواده برای نقش مراقب مجاز نیست.",
                )
            caregiver_user_id = actor.id

        statuses = (status_filter,) if status_filter is not None else None
        requests = self.care_repo.list_service_requests(
            family_user_id=family_user_id,
            caregiver_user_id=caregiver_user_id,
            recipient_id=recipient_id,
            statuses=statuses,
        )
        return [self._serialize_service_request(req) for req in requests]

    def get_service_request(self, actor: User, request_id: int) -> ServiceRequestResponse:
        req = self.care_repo.get_service_request(request_id)
        if not req:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="درخواست یافت نشد.")
        if actor.role == UserRole.FAMILY and req.family_user_id != actor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="شما مجوز مشاهده این درخواست خدمت را ندارید.",
            )
        if actor.role == UserRole.CAREGIVER and req.caregiver_user_id != actor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="این درخواست متعلق به شما نیست.",
            )
        return self._serialize_service_request(req)

    def accept_service_request(
        self, caregiver_user: User, request_id: int
    ) -> ServiceRequestResponse:
        req = self.care_repo.get_service_request(request_id, for_update=True)
        if not req:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="درخواست یافت نشد.")
        if req.caregiver_user_id != caregiver_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="این درخواست متعلق به شما نیست.")
        if req.status != ServiceRequestStatus.SUBMITTED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="تنها درخواست‌های در وضعیت ثبت‌شده (Submitted) قابل پذیرش هستند.",
            )

        saved = self._save_service_status(req, ServiceRequestStatus.CONFIRMED, reason=None)
        self.notif_adapter.send_alert(
            f"family:{saved.family_user_id}",
            "پذیرش درخواست خدمت",
            f"درخواست شماره {saved.id} توسط مراقب پذیرفته شد و در برنامه کاری ثبت گردید.",
        )
        return self._serialize_service_request(saved)

    def reject_service_request(
        self, caregiver_user: User, request_id: int, reason: Optional[str] = None
    ) -> ServiceRequestResponse:
        req = self.care_repo.get_service_request(request_id, for_update=True)
        if not req:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="درخواست یافت نشد.")
        if req.caregiver_user_id != caregiver_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="این درخواست متعلق به شما نیست.")
        if req.status != ServiceRequestStatus.SUBMITTED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="تنها درخواست‌های در وضعیت ثبت‌شده (Submitted) قابل رد هستند.",
            )

        saved = self._save_service_status(req, ServiceRequestStatus.REJECTED, reason=reason)
        self.notif_adapter.send_alert(
            f"family:{saved.family_user_id}",
            "رد درخواست خدمت",
            f"درخواست شماره {saved.id} توسط مراقب رد شد؛ می‌توانید مراقب جایگزین انتخاب کنید.",
        )
        self.notif_adapter.send_alert(
            "center:managers",
            "رد درخواست خدمت توسط مراقب",
            f"درخواست شماره {saved.id} توسط مراقب {caregiver_user.id} رد شد.",
        )
        return self._serialize_service_request(saved)

    def cancel_service_request(
        self, actor: User, request_id: int, reason: Optional[str] = None
    ) -> ServiceRequestResponse:
        req = self.care_repo.get_service_request(request_id, for_update=True)
        if not req:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="درخواست یافت نشد.")
        if actor.role == UserRole.FAMILY:
            if req.family_user_id != actor.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="شما مجوز لغو این درخواست خدمت را ندارید.",
                )
            allowed_from = {ServiceRequestStatus.SUBMITTED, ServiceRequestStatus.CONFIRMED}
        elif actor.role == UserRole.CAREGIVER:
            if req.caregiver_user_id != actor.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="این درخواست متعلق به شما نیست.",
                )
            allowed_from = {ServiceRequestStatus.CONFIRMED, ServiceRequestStatus.IN_PROGRESS}
        else:
            allowed_from = {
                ServiceRequestStatus.SUBMITTED,
                ServiceRequestStatus.CONFIRMED,
                ServiceRequestStatus.IN_PROGRESS,
            }

        if req.status not in allowed_from:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"لغو درخواست در وضعیت '{req.status.value}' برای نقش '{actor.role.value}' مجاز نیست (BR-08).",
            )

        saved = self._save_service_status(req, ServiceRequestStatus.CANCELLED, reason=reason)
        if actor.role != UserRole.FAMILY:
            self.notif_adapter.send_alert(
                f"family:{saved.family_user_id}",
                "لغو درخواست خدمت",
                f"درخواست شماره {saved.id} لغو شد.",
            )
        if actor.role != UserRole.CAREGIVER:
            self.notif_adapter.send_alert(
                f"caregiver:{saved.caregiver_user_id}",
                "لغو درخواست خدمت",
                f"درخواست شماره {saved.id} لغو شد و بازه زمانی آزاد گردید.",
            )
        return self._serialize_service_request(saved)

    def update_service_status(
        self,
        caregiver_user: User,
        request_id: int,
        new_status: ServiceRequestStatus,
        reason: Optional[str] = None,
    ) -> ServiceRequestResponse:
        req = self.care_repo.get_service_request(request_id, for_update=True)
        if not req:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="درخواست یافت نشد.")
        if req.caregiver_user_id != caregiver_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="عدم مجوز تغییر وضعیت درخواست.")

        allowed = _CAREGIVER_ALLOWED_TRANSITIONS.get(req.status, set())
        if new_status not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"تغییر وضعیت از '{req.status.value}' به '{new_status.value}' مجاز نیست (BR-08).",
            )

        saved = self._save_service_status(req, new_status, reason=reason)
        if new_status == ServiceRequestStatus.CONFIRMED:
            self.notif_adapter.send_alert(
                f"family:{saved.family_user_id}",
                "پذیرش درخواست خدمت",
                f"درخواست شماره {saved.id} توسط مراقب پذیرفته شد.",
            )
        elif new_status == ServiceRequestStatus.REJECTED:
            self.notif_adapter.send_alert(
                f"family:{saved.family_user_id}",
                "رد درخواست خدمت",
                f"درخواست شماره {saved.id} توسط مراقب رد شد.",
            )
            self.notif_adapter.send_alert(
                "center:managers",
                "رد درخواست خدمت توسط مراقب",
                f"درخواست شماره {saved.id} توسط مراقب {caregiver_user.id} رد شد.",
            )
        else:
            self.notif_adapter.send_alert(
                f"family:{saved.family_user_id}",
                "به‌روزرسانی وضعیت خدمت",
                f"وضعیت درخواست شماره {saved.id} به '{new_status.value}' تغییر یافت.",
            )
        return self._serialize_service_request(saved)

    def _save_service_status(
        self,
        req: ServiceRequest,
        new_status: ServiceRequestStatus,
        *,
        reason: Optional[str] = None,
    ) -> ServiceRequest:
        req.status = new_status
        if new_status in (ServiceRequestStatus.REJECTED, ServiceRequestStatus.CANCELLED):
            req.status_reason = reason
        elif new_status == ServiceRequestStatus.CONFIRMED:
            req.status_reason = None
        req.updated_at = utcnow()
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
        self.get_recipient_for_caregiver(caregiver_user, data.recipient_id)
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

    def register_caregiver_account(
        self, data: CaregiverRegisterRequest
    ) -> CaregiverManagerResponse:
        if self.user_repo.get_by_username(data.username):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="نام کاربری قبلاً ثبت شده است.",
            )
        password_hash = hash_password(data.password)
        try:
            profile = self.care_repo.create_caregiver_with_account(
                username=data.username,
                password_hash=password_hash,
                full_name=data.full_name,
                phone=data.phone,
                skills=data.skills,
                experience_years=data.experience_years,
                approx_zone=data.approx_zone,
                available_slots=data.available_slots,
                is_active=data.is_active,
            )
        except DuplicateUsername as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="نام کاربری قبلاً ثبت شده است.",
            ) from exc
        return self._serialize_caregiver(profile, booked_slots_override=[], include_manager_fields=True)

    def upsert_caregiver_profile(
        self, data: CaregiverProfileUpsert
    ) -> CaregiverManagerResponse:
        user = self.care_repo.get_responsible_user(data.user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="کاربر مراقب یافت نشد.",
            )
        if user.role != UserRole.CAREGIVER:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="نقش کاربر انتخاب‌شده مراقب نیست.",
            )

        existing = self.care_repo.get_caregiver_profile_by_user(data.user_id)
        if existing:
            existing.skills = data.skills
            existing.experience_years = data.experience_years
            existing.approx_zone = data.approx_zone
            existing.available_slots = data.available_slots
            existing.is_active = data.is_active
            saved = self.care_repo.upsert_caregiver_profile(existing)
        else:
            profile = CaregiverProfile(
                user_id=data.user_id,
                skills=data.skills,
                experience_years=data.experience_years,
                approx_zone=data.approx_zone,
                available_slots=data.available_slots,
                is_active=data.is_active,
            )
            saved = self.care_repo.upsert_caregiver_profile(profile)
        booked = self.care_repo.get_booked_slots_for_caregivers([saved.user_id]).get(saved.user_id, [])
        return self._serialize_caregiver(saved, booked_slots_override=booked, include_manager_fields=True)

    def get_caregiver_profile(
        self, actor: User, caregiver_user_id: int, *, manager_view: bool = False
    ) -> CaregiverProfileResponse | CaregiverManagerResponse:
        if actor.role == UserRole.CAREGIVER and actor.id != caregiver_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="شما فقط مجاز به مشاهده پروفایل خودتان هستید.",
            )
        profile = self.care_repo.get_caregiver_profile_by_user(caregiver_user_id)
        if not profile or not profile.user or profile.user.role != UserRole.CAREGIVER:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="پروفایل مراقب یافت نشد.",
            )
        booked = self.care_repo.get_booked_slots_for_caregivers([profile.user_id]).get(
            profile.user_id, []
        )
        return self._serialize_caregiver(
            profile,
            booked_slots_override=booked,
            include_manager_fields=manager_view,
        )

    def update_caregiver_profile(
        self, caregiver_user_id: int, data: CaregiverProfileUpdate
    ) -> CaregiverManagerResponse:
        profile = self.care_repo.get_caregiver_profile_by_user(caregiver_user_id)
        if not profile or not profile.user or profile.user.role != UserRole.CAREGIVER:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="پروفایل مراقب یافت نشد.",
            )
        updates = data.model_dump(exclude_unset=True)
        for user_field in ("full_name", "phone"):
            if user_field in updates:
                setattr(profile.user, user_field, updates.pop(user_field))
        for field, value in updates.items():
            setattr(profile, field, value)
        saved = self.care_repo.save_caregiver_profile(profile, profile.user)
        booked = self.care_repo.get_booked_slots_for_caregivers([saved.user_id]).get(saved.user_id, [])
        return self._serialize_caregiver(saved, booked_slots_override=booked, include_manager_fields=True)

    def update_caregiver_availability(
        self, actor: User, caregiver_user_id: int, data: CaregiverSelfAvailabilityUpdate
    ) -> CaregiverManagerResponse:
        if actor.role == UserRole.CAREGIVER and actor.id != caregiver_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="شما فقط مجاز به ویرایش برنامه کاری خودتان هستید.",
            )
        profile = self.care_repo.get_caregiver_profile_by_user(caregiver_user_id)
        if not profile or not profile.user or profile.user.role != UserRole.CAREGIVER:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="پروفایل مراقب یافت نشد.",
            )
        profile.available_slots = data.available_slots
        if (
            isinstance(data, CaregiverAvailabilityUpdate)
            and "is_active" in data.model_fields_set
            and actor.role == UserRole.CENTER_MANAGER
        ):
            profile.is_active = data.is_active
        saved = self.care_repo.save_caregiver_profile(profile)
        booked = self.care_repo.get_booked_slots_for_caregivers([saved.user_id]).get(saved.user_id, [])
        return self._serialize_caregiver(saved, booked_slots_override=booked, include_manager_fields=True)

    def search_caregivers(
        self,
        *,
        q: Optional[str] = None,
        skill: Optional[str] = None,
        approx_zone: Optional[str] = None,
        min_experience: Optional[int] = None,
        slot: Optional[str] = None,
        starts_at: Optional[datetime] = None,
        ends_at: Optional[datetime] = None,
        is_active: Optional[bool] = None,
        available_only: bool = False,
        manager_view: bool = False,
    ) -> list[CaregiverProfileResponse] | list[CaregiverManagerResponse]:
        if (starts_at is None) != (ends_at is None):
            raise HTTPException(
                status_code=422,
                detail="هر دو فیلد starts_at و ends_at باید با هم ارسال شوند.",
            )
        if starts_at is not None and ends_at is not None:
            starts_at = _ensure_utc(starts_at)
            ends_at = _ensure_utc(ends_at)
            if ends_at <= starts_at:
                raise HTTPException(
                    status_code=422,
                    detail="زمان پایان باید بعد از زمان شروع باشد.",
                )

        if available_only and is_active is False:
            return []
        active_filter = True if available_only else is_active

        profiles = self.care_repo.list_caregivers(
            is_active=active_filter,
            min_experience=min_experience,
            starts_at=starts_at,
            ends_at=ends_at,
        )
        booked_map = self.care_repo.get_booked_slots_for_caregivers([p.user_id for p in profiles])

        q_norm = _normalize_search(q) if q and q.strip() else None
        skill_norm = _normalize_search(skill) if skill and skill.strip() else None
        zone_norm = _normalize_search(approx_zone) if approx_zone and approx_zone.strip() else None
        slot_norm = _normalize_search(slot) if slot and slot.strip() else None

        results = []
        for profile in profiles:
            serialized = self._serialize_caregiver(
                profile,
                booked_slots_override=booked_map.get(profile.user_id, []),
                include_manager_fields=manager_view,
            )
            if skill_norm and skill_norm not in _normalize_search(profile.skills):
                continue
            if zone_norm and zone_norm not in _normalize_search(profile.approx_zone):
                continue
            if q_norm:
                haystack_parts = [serialized.full_name, profile.skills, profile.approx_zone]
                if manager_view and profile.user:
                    haystack_parts.append(profile.user.username)
                if q_norm not in _normalize_search(" ".join(haystack_parts)):
                    continue
            if slot_norm:
                booked_match = any(
                    slot_norm == _normalize_search(booked) for booked in serialized.booked_slot_list
                )
                free_match = any(
                    slot_norm in _normalize_search(free) for free in serialized.free_slot_list
                )
                if booked_match or not free_match:
                    continue
            if available_only and not slot_norm and starts_at is None and not serialized.free_slot_list:
                continue
            results.append(serialized)
        return results

    def get_caregiver_schedule(
        self,
        actor: User,
        caregiver_user_id: int,
        *,
        include_completed: bool = True,
        status_filter: Optional[ServiceRequestStatus] = None,
    ) -> CaregiverScheduleResponse:
        if actor.role == UserRole.CAREGIVER and actor.id != caregiver_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="شما فقط مجاز به مشاهده برنامه کاری خودتان هستید.",
            )
        profile = self.care_repo.get_caregiver_profile_by_user(caregiver_user_id)
        if not profile or not profile.user or profile.user.role != UserRole.CAREGIVER:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="پروفایل مراقب یافت نشد.",
            )
        if status_filter is not None:
            if status_filter not in BOOKING_STATUSES:
                raise HTTPException(
                    status_code=422,
                    detail="برنامه کاری فقط شامل درخواست‌های تأییدشده، در حال انجام یا پایان‌یافته است.",
                )
            statuses = (status_filter,)
        elif include_completed:
            statuses = BOOKING_STATUSES
        else:
            statuses = (ServiceRequestStatus.CONFIRMED, ServiceRequestStatus.IN_PROGRESS)

        scheduled_requests = self.care_repo.list_service_requests(
            caregiver_user_id=caregiver_user_id,
            statuses=statuses,
            order_chronological=True,
        )
        all_booked = self.care_repo.get_booked_slots_for_caregivers([caregiver_user_id]).get(
            caregiver_user_id, []
        )
        serialized_profile = self._serialize_caregiver(
            profile, booked_slots_override=all_booked, include_manager_fields=False
        )
        items = [
            CaregiverScheduleItem(
                request_id=req.id,
                recipient_id=req.recipient_id,
                recipient_name=req.recipient.full_name if req.recipient else f"Recipient #{req.recipient_id}",
                family_user_id=req.family_user_id,
                scheduled_slot=req.scheduled_slot,
                starts_at=_ensure_utc(req.starts_at),
                ends_at=_ensure_utc(req.ends_at),
                status=req.status,
                notes=req.notes,
                created_at=_ensure_utc(req.created_at),
                updated_at=_ensure_utc(req.updated_at),
            )
            for req in scheduled_requests
        ]
        return CaregiverScheduleResponse(
            caregiver_user_id=profile.user_id,
            caregiver_name=serialized_profile.full_name,
            approx_zone=profile.approx_zone,
            is_active=bool(profile.is_active),
            available_slots=serialized_profile.available_slot_list,
            booked_slots=serialized_profile.booked_slot_list,
            free_slots=serialized_profile.free_slot_list,
            scheduled_requests=items,
        )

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
