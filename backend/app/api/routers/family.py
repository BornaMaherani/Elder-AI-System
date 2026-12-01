from fastapi import APIRouter, Depends, Response, status

from app.api.deps import get_care_service, require_roles
from app.models.domain import User, UserRole
from app.schemas.care import (
    CareContactCreate,
    CareContactResponse,
    CareContactUpdate,
    CareMatchingRequest,
    CareRecipientCareResponse,
    CareRecipientCreate,
    CareRecipientResponse,
    CareRecipientUpdate,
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


@router.get("/profiles", response_model=list[CareRecipientResponse])
def list_profiles(
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.list_care_recipients(family_user)


@router.get("/profiles/{recipient_id}", response_model=CareRecipientResponse)
def get_profile(
    recipient_id: int,
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_recipient_for_family(family_user, recipient_id)


@router.patch("/profiles/{recipient_id}", response_model=CareRecipientResponse)
def update_profile(
    recipient_id: int,
    payload: CareRecipientUpdate,
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.update_care_recipient(family_user, recipient_id, payload)


@router.get("/profiles/{recipient_id}/care", response_model=CareRecipientCareResponse)
def get_assigned_care_profile(
    recipient_id: int,
    actor: User = Depends(require_roles(UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_recipient_for_caregiver(actor, recipient_id)


@router.get("/profiles/{recipient_id}/contacts", response_model=list[CareContactResponse])
def list_contacts(
    recipient_id: int,
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.list_contacts(family_user, recipient_id)


@router.post(
    "/profiles/{recipient_id}/contacts",
    response_model=CareContactResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_contact(
    recipient_id: int,
    payload: CareContactCreate,
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.add_contact(family_user, recipient_id, payload)


@router.patch("/profiles/{recipient_id}/contacts/{contact_id}", response_model=CareContactResponse)
def update_contact(
    recipient_id: int,
    contact_id: int,
    payload: CareContactUpdate,
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.update_contact(family_user, recipient_id, contact_id, payload)


@router.delete("/profiles/{recipient_id}/contacts/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_contact(
    recipient_id: int,
    contact_id: int,
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    care_svc.remove_contact(family_user, recipient_id, contact_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
