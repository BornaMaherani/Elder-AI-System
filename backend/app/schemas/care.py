from datetime import datetime
from typing import Optional
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.models.domain import ServiceRequestStatus, TaskPriority, TaskStatus


class CareRecipientCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    age: int = Field(..., ge=1, le=130)
    care_needs: Optional[str] = None
    daily_routine: Optional[str] = None
    emergency_contacts: str = Field(..., min_length=5)


class CareRecipientResponse(BaseModel):
    id: int
    family_user_id: int
    full_name: str
    age: int
    care_needs: Optional[str]
    daily_routine: Optional[str]
    emergency_contacts: str

    model_config = ConfigDict(from_attributes=True)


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
    recipient_id: int
    assigned_caregiver_id: int
    title: str = Field(..., min_length=2, max_length=160)
    task_type: str = Field(..., pattern=r"^(medication|meal|walk|visit|routine)$")
    due_time: datetime
    priority: TaskPriority = TaskPriority.NORMAL


class DailyTaskStatusUpdate(BaseModel):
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

    model_config = ConfigDict(from_attributes=True)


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
