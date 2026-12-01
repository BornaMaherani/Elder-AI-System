from fastapi import APIRouter, Depends, status

from app.api.deps import get_care_service, require_roles
from app.models.domain import User, UserRole
from app.schemas.care import (
    DailyReportCreate,
    DailyReportResponse,
    ServiceRequestResponse,
    ServiceRequestStatusUpdate,
)
from app.services.care_service import CareCoordinationService

router = APIRouter(tags=["Caregiver Operations"])


@router.put("/care-requests/{request_id}/accept", response_model=ServiceRequestResponse)
def accept_request(
    request_id: int,
    caregiver_user: User = Depends(require_roles(UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.accept_service_request(caregiver_user, request_id)


@router.patch("/care-requests/{request_id}/status", response_model=ServiceRequestResponse)
def update_request_status(
    request_id: int,
    payload: ServiceRequestStatusUpdate,
    caregiver_user: User = Depends(require_roles(UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.update_service_status(caregiver_user, request_id, payload.status)


@router.post("/daily-reports", response_model=DailyReportResponse, status_code=status.HTTP_201_CREATED)
def submit_report(
    payload: DailyReportCreate,
    caregiver_user: User = Depends(require_roles(UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.submit_daily_report(caregiver_user, payload)
