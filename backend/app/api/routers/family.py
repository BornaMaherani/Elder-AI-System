from fastapi import APIRouter, Depends, status

from app.api.deps import get_care_service, require_roles
from app.models.domain import User, UserRole
from app.schemas.care import (
    CareMatchingRequest,
    CareRecipientCreate,
    CareRecipientResponse,
    ReviewCreate,
    ReviewResponse,
    ServiceRequestCreate,
    ServiceRequestResponse,
)
from app.services.care_service import CareCoordinationService

router = APIRouter(tags=["Family & Care Profile"])


@router.post("/profiles", response_model=CareRecipientResponse, status_code=status.HTTP_201_CREATED)
def create_profile(
    payload: CareRecipientCreate,
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.create_care_recipient(family_user, payload)


@router.get("/profiles/{recipient_id}", response_model=CareRecipientResponse)
def get_profile(
    recipient_id: int,
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_recipient_for_family(family_user, recipient_id)


@router.post("/care-matching")
def match_caregivers(
    payload: CareMatchingRequest,
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.match_caregivers(family_user, payload.recipient_id, payload.natural_language_need)


@router.post("/care-requests", response_model=ServiceRequestResponse, status_code=status.HTTP_201_CREATED)
def submit_service_request(
    payload: ServiceRequestCreate,
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.create_service_request(family_user, payload)


@router.post("/reviews", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
def submit_review(
    payload: ReviewCreate,
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.create_review(family_user, payload)
