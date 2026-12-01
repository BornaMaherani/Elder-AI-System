import re
from datetime import datetime, timezone
from typing import Annotated, Literal, Optional

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.models.domain import ServiceRequestStatus, TaskPriority, TaskStatus


PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
TaskTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
MedicationName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Age = Annotated[int, Field(ge=1, le=130, strict=True)]
ResourceId = Annotated[int, Field(gt=0)]
TaskCategory = Literal["medication", "meal", "walk", "visit", "routine"]
ContactType = Literal["responsible", "emergency"]

_LOCAL_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_PHONE_FORMAT = re.compile(r"\+?[0-9]{8,15}\Z")
_PHONE_IN_TEXT = re.compile(r"(?<![\w+])\+?[0-9](?:[ ()\t-]*[0-9]){7,14}(?!\w)")


def _normalize_phone(phone: str) -> str:
    value = re.sub(r"[\s()-]", "", phone.translate(_LOCAL_DIGITS))
    if not _PHONE_FORMAT.fullmatch(value):
        raise ValueError("Provide a valid phone number.")
    return value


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
    recipient_id: int
    caregiver_user_id: int
    scheduled_slot: str = Field(..., min_length=3, max_length=100)
    notes: Optional[str] = None
    starts_at: Optional[AwareDatetime] = None
    ends_at: Optional[AwareDatetime] = None

    @model_validator(mode="after")
    def validate_booking_window(self):
        if (self.starts_at is None) != (self.ends_at is None):
            raise ValueError("Provide both starts_at and ends_at.")
        if self.starts_at is not None and self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at.")
        return self


class ServiceRequestStatusUpdate(BaseModel):
    status: ServiceRequestStatus


class ServiceRequestResponse(BaseModel):
    id: int
    recipient_id: int
    family_user_id: int
    caregiver_user_id: int
    scheduled_slot: str
    notes: Optional[str]
    status: ServiceRequestStatus
    starts_at: Optional[AwareDatetime] = None
    ends_at: Optional[AwareDatetime] = None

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


class CaregiverProfileUpsert(BaseModel):
    user_id: int
    skills: str = Field(..., min_length=2)
    experience_years: int = Field(..., ge=0, le=60)
    approx_zone: str = Field(..., min_length=2, max_length=100)
    available_slots: str = Field(..., min_length=3)


class CaregiverProfileResponse(BaseModel):
    id: int
    user_id: int
    skills: str
    experience_years: int
    approx_zone: str
    available_slots: str
    booked_slots: str

    model_config = ConfigDict(from_attributes=True)
