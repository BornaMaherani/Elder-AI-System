from typing import Optional
from fastapi import APIRouter, Body, Depends, Query, status
from pydantic import AwareDatetime

from app.api.deps import get_care_service, require_roles
from app.models.domain import ServiceRequestStatus, User, UserRole
from app.schemas.care import (
    CaregiverManagerResponse,
    CaregiverProfileResponse,
    CaregiverScheduleResponse,
    CaregiverSelfAvailabilityUpdate,
    DailyReportCreate,
    DailyReportResponse,
    ServiceRequestActionReason,
    ServiceRequestResponse,
    ServiceRequestStatusUpdate,
)
from app.services.care_service import CareCoordinationService

router = APIRouter(tags=["Caregiver Operations"])


@router.get("/caregivers", response_model=list[CaregiverProfileResponse])
def search_caregivers(
    q: Optional[str] = Query(default=None, max_length=120),
    skill: Optional[str] = Query(default=None, max_length=100),
    approx_zone: Optional[str] = Query(default=None, max_length=100),
    min_experience: Optional[int] = Query(default=None, ge=0, le=60),
    slot: Optional[str] = Query(default=None, max_length=100),
    starts_at: Optional[AwareDatetime] = Query(default=None),
    ends_at: Optional[AwareDatetime] = Query(default=None),
    available_only: bool = Query(default=True),
    _actor: User = Depends(require_roles(UserRole.FAMILY, UserRole.CENTER_MANAGER)),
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
        available_only=available_only,
        manager_view=False,
    )


@router.get("/caregivers/me", response_model=CaregiverManagerResponse)
def get_my_caregiver_profile(
    caregiver_user: User = Depends(require_roles(UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_caregiver_profile(caregiver_user, caregiver_user.id, manager_view=True)


@router.put("/caregivers/me/availability", response_model=CaregiverManagerResponse)
def update_my_availability(
    payload: CaregiverSelfAvailabilityUpdate,
    caregiver_user: User = Depends(require_roles(UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.update_caregiver_availability(caregiver_user, caregiver_user.id, payload)


@router.get("/caregivers/me/schedule", response_model=CaregiverScheduleResponse)
def get_my_schedule(
    include_completed: bool = Query(default=True),
    status_filter: Optional[ServiceRequestStatus] = Query(default=None, alias="status"),
    caregiver_user: User = Depends(require_roles(UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_caregiver_schedule(
        caregiver_user,
        caregiver_user.id,
        include_completed=include_completed,
        status_filter=status_filter,
    )


@router.get("/caregivers/{caregiver_user_id}", response_model=CaregiverProfileResponse)
def get_caregiver_detail(
    caregiver_user_id: int,
    actor: User = Depends(
        require_roles(UserRole.FAMILY, UserRole.CENTER_MANAGER, UserRole.CAREGIVER)
    ),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_caregiver_profile(actor, caregiver_user_id, manager_view=False)


@router.get("/care-requests", response_model=list[ServiceRequestResponse])
def list_service_requests(
    status_filter: Optional[ServiceRequestStatus] = Query(default=None, alias="status"),
    recipient_id: Optional[int] = Query(default=None, gt=0),
    caregiver_user_id: Optional[int] = Query(default=None, gt=0),
    family_user_id: Optional[int] = Query(default=None, gt=0),
    actor: User = Depends(
        require_roles(UserRole.FAMILY, UserRole.CAREGIVER, UserRole.CENTER_MANAGER)
    ),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.list_service_requests(
        actor,
        status_filter=status_filter,
        recipient_id=recipient_id,
        caregiver_user_id=caregiver_user_id,
        family_user_id=family_user_id,
    )


@router.get("/care-requests/{request_id}", response_model=ServiceRequestResponse)
def get_service_request(
    request_id: int,
    actor: User = Depends(
        require_roles(UserRole.FAMILY, UserRole.CAREGIVER, UserRole.CENTER_MANAGER)
    ),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_service_request(actor, request_id)


@router.put("/care-requests/{request_id}/accept", response_model=ServiceRequestResponse)
def accept_request(
    request_id: int,
    caregiver_user: User = Depends(require_roles(UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.accept_service_request(caregiver_user, request_id)


@router.put("/care-requests/{request_id}/reject", response_model=ServiceRequestResponse)
def reject_request(
    request_id: int,
    payload: Optional[ServiceRequestActionReason] = Body(default=None),
    caregiver_user: User = Depends(require_roles(UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.reject_service_request(
        caregiver_user, request_id, payload.reason if payload else None
    )


@router.put("/care-requests/{request_id}/cancel", response_model=ServiceRequestResponse)
def cancel_request(
    request_id: int,
    payload: Optional[ServiceRequestActionReason] = Body(default=None),
    actor: User = Depends(
        require_roles(UserRole.FAMILY, UserRole.CAREGIVER, UserRole.CENTER_MANAGER)
    ),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.cancel_service_request(
        actor, request_id, payload.reason if payload else None
    )


@router.patch("/care-requests/{request_id}/status", response_model=ServiceRequestResponse)
def update_request_status(
    request_id: int,
    payload: ServiceRequestStatusUpdate,
    caregiver_user: User = Depends(require_roles(UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.update_service_status(
        caregiver_user, request_id, payload.status, payload.reason
    )


@router.post("/daily-reports", response_model=DailyReportResponse, status_code=status.HTTP_201_CREATED)
def submit_report(
    payload: DailyReportCreate,
    caregiver_user: User = Depends(require_roles(UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.submit_daily_report(caregiver_user, payload)
