from fastapi import APIRouter, Depends, status

from app.api.deps import get_care_service, require_roles
from app.models.domain import User, UserRole
from app.schemas.care import CaregiverProfileResponse, CaregiverProfileUpsert
from app.services.care_service import CareCoordinationService

router = APIRouter(prefix="/center", tags=["Care Center Management"])


@router.post("/caregivers", response_model=CaregiverProfileResponse, status_code=status.HTTP_201_CREATED)
def register_caregiver_profile(
    payload: CaregiverProfileUpsert,
    _manager: User = Depends(require_roles(UserRole.CENTER_MANAGER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.upsert_caregiver_profile(payload)


@router.get("/analytics-report")
def get_center_analytics_report(
    _manager: User = Depends(require_roles(UserRole.CENTER_MANAGER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_center_analytics()
