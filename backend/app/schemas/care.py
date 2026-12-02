import re
from datetime import datetime, timezone
from typing import Annotated, Literal, Optional

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.models.domain import ServiceRequestStatus, TaskPriority, TaskStatus
from app.schemas.auth import RegistrationPassword


PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
TaskTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
MedicationName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Age = Annotated[int, Field(ge=1, le=130, strict=True)]
ResourceId = Annotated[int, Field(gt=0)]
TaskCategory = Literal["medication", "meal", "walk", "visit", "routine"]
ContactType = Literal["responsible", "emergency"]

_LOCAL_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_PERSIAN_NORMALIZE = str.maketrans({"ي": "ی", "ك": "ک"})
_PHONE_FORMAT = re.compile(r"\+?[0-9]{8,15}\Z")
_PHONE_IN_TEXT = re.compile(r"(?<![\w+])\+?[0-9](?:[ ()\t-]*[0-9]){7,14}(?!\w)")


def _normalize_phone(phone: str) -> str:
    value = re.sub(r"[\s()-]", "", phone.translate(_LOCAL_DIGITS))
    if not _PHONE_FORMAT.fullmatch(value):
        raise ValueError("Provide a valid phone number.")
    return value


def parse_csv_items(raw: str | list[str] | None) -> list[str]:
    if raw is None:
        return []
    parts = raw if isinstance(raw, list) else re.split(r"[,،]", raw)
    seen: dict[str, str] = {}
    for part in parts:
        if not isinstance(part, str):
            raise ValueError("Items must be strings.")
        cleaned = " ".join(part.strip().split())
        if cleaned:
            key = cleaned.translate(_PERSIAN_NORMALIZE).casefold()
            if key not in seen:
                seen[key] = cleaned
    return list(seen.values())


def _normalize_csv_field(value: str | list[str], *, label: str, min_item_length: int = 2) -> str:
    items = parse_csv_items(value)
    if not items:
        raise ValueError(f"At least one valid {label} entry is required.")
    if any(len(item) < min_item_length for item in items):
        raise ValueError(f"Each {label} entry must be at least {min_item_length} characters.")
    return ", ".join(items)


def _normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class CareContactCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: PersonName | None = None
    phone: str = Field(max_length=32)
    relationship_to_recipient: str | None = Field(default=None, max_length=80)
    contact_type: ContactType = "responsible"

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, phone: str | None) -> str | None:
        return _normalize_phone(phone) if phone is not None else None


class CareContactUpdate(CareContactCreate):
    phone: str | None = Field(default=None, max_length=32)
    contact_type: ContactType | None = None

    @field_validator("phone", "contact_type")
    @classmethod
    def non_null_contact_fields(cls, value):
        if value is None:
            raise ValueError("This field cannot be null.")
        return value


class CareContactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str | None
    phone: str
    relationship_to_recipient: str | None
    contact_type: ContactType


class _ProfileContactInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    emergency_contacts: str | None = Field(default=None, max_length=4000)
    contacts: list[CareContactCreate] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_contacts(self):
        if {"emergency_contacts", "contacts"} <= self.model_fields_set:
            raise ValueError("Use contacts or emergency_contacts for a single request.")
        if self.model_fields_set & {"emergency_contacts", "contacts"} and not self.contact_entries():
            raise ValueError("At least one valid responsible contact phone is required.")
        return self

    def contact_entries(self) -> list[CareContactCreate]:
        if self.contacts is not None:
            return self.contacts
        phones = dict.fromkeys(
            _normalize_phone(match.group())
            for match in _PHONE_IN_TEXT.finditer((self.emergency_contacts or "").translate(_LOCAL_DIGITS))
        )
        return [CareContactCreate(phone=phone, contact_type="emergency") for phone in phones]


class CareRecipientCreate(_ProfileContactInput):
    full_name: PersonName
    age: Age
    care_needs: Optional[str] = None
    daily_routine: Optional[str] = None
    required_activities: str | None = None

    @model_validator(mode="after")
    def require_initial_contact(self):
        if not self.contact_entries():
            raise ValueError("At least one valid responsible contact phone is required.")
        return self


class CareRecipientUpdate(_ProfileContactInput):
    full_name: PersonName | None = None
    age: Age | None = None
    care_needs: str | None = None
    daily_routine: str | None = None
    required_activities: str | None = None

    @field_validator("full_name", "age")
    @classmethod
    def non_null_profile_fields(cls, value):
        if value is None:
            raise ValueError("This field cannot be null.")
        return value


class CareRecipientCareResponse(BaseModel):
    id: int
    full_name: str
    age: int
    care_needs: Optional[str]
    daily_routine: Optional[str]
    required_activities: str | None

    model_config = ConfigDict(from_attributes=True)


class CareRecipientResponse(CareRecipientCareResponse):
    family_user_id: int
    emergency_contacts: str
    contacts: list[CareContactResponse]


class CareMatchingRequest(BaseModel):
    recipient_id: int
    natural_language_need: str = Field(..., min_length=5, max_length=1000)


class ServiceRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_id: ResourceId
    caregiver_user_id: ResourceId
    scheduled_slot: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=100)]
    notes: Optional[str] = Field(default=None, max_length=2000)
    starts_at: Optional[AwareDatetime] = None
    ends_at: Optional[AwareDatetime] = None

    @field_validator("scheduled_slot")
    @classmethod
    def normalize_slot(cls, value: str) -> str:
        collapsed = " ".join(value.split())
        if len(collapsed) < 3:
            raise ValueError("scheduled_slot must be at least 3 characters.")
        return collapsed

    @field_validator("notes")
    @classmethod
    def normalize_notes(cls, value: str | None) -> str | None:
        return _normalize_optional_text(value)

    @model_validator(mode="after")
    def validate_booking_window(self):
        if (self.starts_at is None) != (self.ends_at is None):
            raise ValueError("Provide both starts_at and ends_at.")
        if self.starts_at is not None and self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at.")
        if self.starts_at is not None:
            self.starts_at = self.starts_at.astimezone(timezone.utc)
            self.ends_at = self.ends_at.astimezone(timezone.utc)
        return self


class ServiceRequestActionReason(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        return _normalize_optional_text(value)


class ServiceRequestStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ServiceRequestStatus
    reason: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        return _normalize_optional_text(value)


class ServiceRequestResponse(BaseModel):
    id: int
    recipient_id: int
    recipient_name: Optional[str] = None
    family_user_id: int
    caregiver_user_id: int
    caregiver_name: Optional[str] = None
    caregiver_approx_zone: Optional[str] = None
    scheduled_slot: str
    notes: Optional[str] = None
    status: ServiceRequestStatus
    status_reason: Optional[str] = None
    starts_at: Optional[AwareDatetime] = None
    ends_at: Optional[AwareDatetime] = None
    created_at: AwareDatetime
    updated_at: AwareDatetime

    model_config = ConfigDict(from_attributes=True)


class DailyTaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_id: ResourceId
    assigned_caregiver_id: ResourceId
    title: TaskTitle
    task_type: TaskCategory
    due_time: datetime
    priority: TaskPriority = TaskPriority.NORMAL
    medication_name: MedicationName | None = None
    instructions: str | None = None

    @field_validator("due_time", mode="before")
    @classmethod
    def require_date_and_time(cls, value):
        if isinstance(value, datetime) or isinstance(value, str) and ("T" in value or " " in value):
            return value
        raise ValueError("Provide both a date and time in ISO 8601 format.")

    @field_validator("due_time")
    @classmethod
    def normalize_due_time(cls, value):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        try:
            return value.astimezone(timezone.utc)
        except OverflowError as exc:
            raise ValueError("The scheduled date is out of range.") from exc


class DailyTaskUpdate(DailyTaskCreate):
    recipient_id: ResourceId | None = Field(default=None, exclude=True)
    assigned_caregiver_id: ResourceId | None = None
    title: TaskTitle | None = None
    task_type: TaskCategory | None = None
    due_time: datetime | None = None
    priority: TaskPriority | None = None

    @field_validator("recipient_id", "assigned_caregiver_id", "title", "task_type", "due_time", "priority", mode="before")
    @classmethod
    def validate_patch_value(cls, value, info):
        if info.field_name == "recipient_id":
            raise ValueError("The care recipient cannot be changed.")
        if value is None:
            raise ValueError("This field cannot be null.")
        return value


class DailyTaskStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TaskStatus


class DailyTaskResponse(BaseModel):
    id: int
    recipient_id: int
    assigned_caregiver_id: int
    title: str
    task_type: str
    due_time: datetime
    priority: TaskPriority
    status: TaskStatus
    last_updated_by_id: Optional[int]
    last_updated_at: Optional[datetime]
    medication_name: str | None
    instructions: str | None

    model_config = ConfigDict(from_attributes=True)


class TaskSchedulingWarning(BaseModel):
    code: Literal["RESPONSIBLE_TIME_CONFLICT"] = "RESPONSIBLE_TIME_CONFLICT"
    message: str = "فرد مسئول در این زمان وظیفهٔ دیگری دارد."


class DailyTaskWriteResponse(DailyTaskResponse):
    scheduling_warning: TaskSchedulingWarning | None = None


class DailyTaskReport(BaseModel):
    total: int
    completed: int
    not_completed: int
    pending: int
    missed: int
    needs_follow_up: int
    items: list[DailyTaskResponse]


class DailyReportCreate(BaseModel):
    recipient_id: int
    report_text: str = Field(..., min_length=5)
    observed_changes: Optional[str] = None
    needs_follow_up: bool = False


class DailyReportResponse(BaseModel):
    id: int
    recipient_id: int
    caregiver_user_id: int
    report_text: str
    observed_changes: Optional[str]
    needs_follow_up: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReviewCreate(BaseModel):
    service_request_id: int
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field(..., min_length=3)


class ReviewResponse(BaseModel):
    id: int
    service_request_id: int
    family_user_id: int
    rating: int
    comment: str

    model_config = ConfigDict(from_attributes=True)


ZoneName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]


class CaregiverProfileUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: ResourceId
    skills: str | list[str]
    experience_years: int = Field(..., ge=0, le=60)
    approx_zone: ZoneName
    available_slots: str | list[str]
    is_active: bool = True

    @field_validator("skills")
    @classmethod
    def normalize_skills(cls, value: str | list[str]) -> str:
        return _normalize_csv_field(value, label="skill", min_item_length=2)

    @field_validator("available_slots")
    @classmethod
    def normalize_slots(cls, value: str | list[str]) -> str:
        return _normalize_csv_field(value, label="available_slot", min_item_length=3)


class CaregiverRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: RegistrationPassword
    full_name: PersonName
    phone: Optional[str] = Field(default=None, max_length=32)
    skills: str | list[str]
    experience_years: int = Field(..., ge=0, le=60)
    approx_zone: ZoneName
    available_slots: str | list[str]
    is_active: bool = True

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str | None) -> str | None:
        cleaned = _normalize_optional_text(value)
        return _normalize_phone(cleaned) if cleaned is not None else None

    @field_validator("skills")
    @classmethod
    def normalize_skills(cls, value: str | list[str]) -> str:
        return _normalize_csv_field(value, label="skill", min_item_length=2)

    @field_validator("available_slots")
    @classmethod
    def normalize_slots(cls, value: str | list[str]) -> str:
        return _normalize_csv_field(value, label="available_slot", min_item_length=3)


class CaregiverProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: PersonName | None = None
    phone: str | None = Field(default=None, max_length=32)
    skills: str | list[str] | None = None
    experience_years: int | None = Field(default=None, ge=0, le=60)
    approx_zone: ZoneName | None = None
    available_slots: str | list[str] | None = None
    is_active: bool | None = None

    @field_validator("full_name", "skills", "experience_years", "approx_zone", "available_slots", "is_active")
    @classmethod
    def non_null_fields(cls, value):
        if value is None:
            raise ValueError("This field cannot be null.")
        return value

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str | None) -> str | None:
        cleaned = _normalize_optional_text(value)
        return _normalize_phone(cleaned) if cleaned is not None else None

    @field_validator("skills")
    @classmethod
    def normalize_skills(cls, value: str | list[str] | None) -> str | None:
        return _normalize_csv_field(value, label="skill", min_item_length=2) if value is not None else None

    @field_validator("available_slots")
    @classmethod
    def normalize_slots(cls, value: str | list[str] | None) -> str | None:
        return (
            _normalize_csv_field(value, label="available_slot", min_item_length=3)
            if value is not None
            else None
        )


class CaregiverSelfAvailabilityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    available_slots: str | list[str]

    @field_validator("available_slots")
    @classmethod
    def normalize_slots(cls, value: str | list[str]) -> str:
        return _normalize_csv_field(value, label="available_slot", min_item_length=3)


class CaregiverAvailabilityUpdate(CaregiverSelfAvailabilityUpdate):
    is_active: bool | None = None

    @field_validator("is_active")
    @classmethod
    def non_null_active(cls, value):
        if value is None:
            raise ValueError("This field cannot be null.")
        return value


class CaregiverProfileResponse(BaseModel):
    id: int
    user_id: int
    full_name: str
    skills: str
    skill_list: list[str]
    experience_years: int
    approx_zone: str
    available_slots: str
    available_slot_list: list[str]
    booked_slots: str
    booked_slot_list: list[str]
    free_slot_list: list[str]
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class CaregiverManagerResponse(CaregiverProfileResponse):
    username: str
    phone: Optional[str] = None


class CaregiverScheduleItem(BaseModel):
    request_id: int
    recipient_id: int
    recipient_name: str
    family_user_id: int
    scheduled_slot: str
    starts_at: Optional[AwareDatetime] = None
    ends_at: Optional[AwareDatetime] = None
    status: ServiceRequestStatus
    notes: Optional[str] = None
    created_at: AwareDatetime
    updated_at: AwareDatetime


class CaregiverScheduleResponse(BaseModel):
    caregiver_user_id: int
    caregiver_name: str
    approx_zone: str
    is_active: bool
    available_slots: list[str]
    booked_slots: list[str]
    free_slots: list[str]
    scheduled_requests: list[CaregiverScheduleItem]
