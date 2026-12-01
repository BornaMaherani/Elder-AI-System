from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import get_care_service, require_roles
from app.models.domain import TaskStatus, User, UserRole
from app.schemas.care import (
    DailyTaskCreate,
    DailyTaskReport,
    DailyTaskResponse,
    DailyTaskStatusUpdate,
    DailyTaskUpdate,
    DailyTaskWriteResponse,
)
from app.services.care_service import CareCoordinationService

router = APIRouter(tags=["Daily Tasks & Summaries"])
TEHRAN = ZoneInfo("Asia/Tehran")


def task_filters(
    day: Annotated[date | None, Query(alias="date")] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    execution_status: Annotated[TaskStatus | None, Query(alias="status")] = None,
) -> dict:
    if day is not None:
        if date_from is not None or date_to is not None:
            raise HTTPException(422, "از تاریخ یا بازهٔ تاریخ استفاده کنید.")
        date_from = date_to = day
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(422, "تاریخ شروع باید قبل از تاریخ پایان یا برابر با آن باشد.")
    try:
        start = datetime.combine(date_from, time.min, TEHRAN).astimezone(timezone.utc) if date_from else None
        end = (
            datetime.combine(date_to + timedelta(days=1), time.min, TEHRAN)
            .astimezone(timezone.utc) if date_to else None
        )
    except OverflowError as exc:
        raise HTTPException(422, "بازهٔ تاریخ خارج از محدودهٔ پشتیبانی است.") from exc
    return {"start": start, "end": end, "execution_status": execution_status}


@router.post("/tasks", response_model=DailyTaskWriteResponse, status_code=status.HTTP_201_CREATED)
def create_daily_task(
    payload: DailyTaskCreate,
    actor: User = Depends(require_roles(UserRole.FAMILY, UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.create_task(actor, payload)


@router.get("/tasks/assigned", response_model=list[DailyTaskResponse])
def list_assigned_tasks(
    filters: dict = Depends(task_filters),
    actor: User = Depends(require_roles(UserRole.FAMILY, UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.list_assigned_tasks(actor, **filters)


@router.get("/profiles/{recipient_id}/tasks", response_model=list[DailyTaskResponse])
def list_profile_tasks(
    recipient_id: int,
    filters: dict = Depends(task_filters),
    actor: User = Depends(require_roles(UserRole.FAMILY, UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.list_recipient_tasks(actor, recipient_id, **filters)


@router.get("/profiles/{recipient_id}/tasks/summary", response_model=DailyTaskReport)
def get_task_report(
    recipient_id: int,
    filters: dict = Depends(task_filters),
    family_user: User = Depends(require_roles(UserRole.FAMILY)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_task_report(family_user, recipient_id, **filters)


@router.get("/tasks/{task_id}", response_model=DailyTaskResponse)
def get_task(
    task_id: int,
    actor: User = Depends(require_roles(UserRole.FAMILY, UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.get_task(actor, task_id)


@router.patch("/tasks/{task_id}", response_model=DailyTaskWriteResponse)
def update_task(
    task_id: int,
    payload: DailyTaskUpdate,
    actor: User = Depends(require_roles(UserRole.FAMILY, UserRole.CAREGIVER)),
    care_svc: CareCoordinationService = Depends(get_care_service),
):
    return care_svc.update_task(actor, task_id, payload)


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
