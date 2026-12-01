from fastapi import APIRouter, Depends, status

from app.api.deps import get_care_service, require_roles
from app.models.domain import User, UserRole
from app.schemas.care import DailyTaskCreate, DailyTaskResponse, DailyTaskStatusUpdate
from app.services.care_service import CareCoordinationService

router = APIRouter(tags=["Daily Tasks & Summaries"])


@router.post("/tasks", response_model=DailyTaskResponse, status_code=status.HTTP_201_CREATED)
def create_daily_task(
    payload: DailyTaskCreate,
    actor: User = Depends(require_roles(UserRole.FAMILY, UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.create_task(actor, payload)


@router.patch("/tasks/{task_id}/status", response_model=DailyTaskResponse)
def update_task_status(
    task_id: int,
    payload: DailyTaskStatusUpdate,
    actor: User = Depends(require_roles(UserRole.FAMILY, UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.update_task_status(actor, task_id, payload.status)


@router.get("/daily-reports/summary/{recipient_id}")
def get_daily_report_summary(
    recipient_id: int,
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_daily_summary(family_user, recipient_id)
