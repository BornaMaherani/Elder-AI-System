from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from pydantic import AwareDatetime

from app.api.deps import get_care_service, require_roles
from app.models.domain import ServiceRequestStatus, User, UserRole
from app.schemas.care import (
    CaregiverAvailabilityUpdate,
    CaregiverManagerResponse,
    CaregiverProfileUpdate,
    CaregiverProfileUpsert,
    CaregiverRegisterRequest,
    CaregiverScheduleResponse,
)
from app.services.care_service import CareCoordinationService

router = APIRouter(prefix="/center", tags=["Care Center Management"])


@router.post("/caregivers", response_model=CaregiverManagerResponse, status_code=status.HTTP_201_CREATED)
def register_caregiver_profile(
    payload: CaregiverProfileUpsert,
    _manager: User = Depends(require_roles(UserRole.CENTER_MANAGER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.upsert_caregiver_profile(payload)


@router.post(
    "/caregivers/register",
    response_model=CaregiverManagerResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_caregiver_account(
    payload: CaregiverRegisterRequest,
    _manager: User = Depends(require_roles(UserRole.CENTER_MANAGER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.register_caregiver_account(payload)


@router.get("/caregivers", response_model=list[CaregiverManagerResponse])
def list_center_caregivers(
    q: Optional[str] = Query(default=None, max_length=120),
    skill: Optional[str] = Query(default=None, max_length=100),
    approx_zone: Optional[str] = Query(default=None, max_length=100),
    min_experience: Optional[int] = Query(default=None, ge=0, le=60),
    slot: Optional[str] = Query(default=None, max_length=100),
    starts_at: Optional[AwareDatetime] = Query(default=None),
    ends_at: Optional[AwareDatetime] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    available_only: bool = Query(default=False),
    _manager: User = Depends(require_roles(UserRole.CENTER_MANAGER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.search_caregivers(
        q=q,
        skill=skill,
        approx_zone=approx_zone,
        min_experience=min_experience,
        slot=slot,
        starts_at=starts_at,
        ends_at=ends_at,
        is_active=is_active,
        available_only=available_only,
        manager_view=True,
    )


@router.get("/caregivers/{caregiver_user_id}", response_model=CaregiverManagerResponse)
def get_center_caregiver(
    caregiver_user_id: int,
    manager: User = Depends(require_roles(UserRole.CENTER_MANAGER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_caregiver_profile(manager, caregiver_user_id, manager_view=True)


@router.patch("/caregivers/{caregiver_user_id}", response_model=CaregiverManagerResponse)
def update_center_caregiver(
    caregiver_user_id: int,
    payload: CaregiverProfileUpdate,
    _manager: User = Depends(require_roles(UserRole.CENTER_MANAGER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.update_caregiver_profile(caregiver_user_id, payload)


@router.put("/caregivers/{caregiver_user_id}/availability", response_model=CaregiverManagerResponse)
def update_center_caregiver_availability(
    caregiver_user_id: int,
    payload: CaregiverAvailabilityUpdate,
    manager: User = Depends(require_roles(UserRole.CENTER_MANAGER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.update_caregiver_availability(manager, caregiver_user_id, payload)


@router.get("/caregivers/{caregiver_user_id}/schedule", response_model=CaregiverScheduleResponse)
def get_center_caregiver_schedule(
    caregiver_user_id: int,
    include_completed: bool = Query(default=True),
    status_filter: Optional[ServiceRequestStatus] = Query(default=None, alias="status"),
    manager: User = Depends(require_roles(UserRole.CENTER_MANAGER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_caregiver_schedule(
        manager,
        caregiver_user_id,
        include_completed=include_completed,
        status_filter=status_filter,
    )


@router.get("/analytics-report")
def get_center_analytics_report(
    _manager: User = Depends(require_roles(UserRole.CENTER_MANAGER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_center_analytics()
