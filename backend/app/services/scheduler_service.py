from datetime import datetime, timedelta, timezone

from app.db.database import SessionLocal
from app.models.domain import TaskStatus
from app.repositories.care_repo import CareRepository
from app.services.adapters.notification_adapter import MockNotificationAdapter

notif_singleton = MockNotificationAdapter()


def check_overdue_critical_tasks() -> int:
    db = SessionLocal()
    try:
        repo = CareRepository(db)
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)
        overdue_tasks = repo.find_overdue_important_tasks(cutoff)
        for task in overdue_tasks:
            task.status = TaskStatus.NEEDS_FOLLOW_UP
            task.delay_alert_sent = True
            task.last_updated_by_id = None
            task.last_updated_at = datetime.now(timezone.utc)
            repo.save_task(task)
            notif_singleton.send_alert(
                f"recipient:{task.recipient_id}:responsible",
                "هشدار تأخیر وظیفه مهم (BR-10)",
                f"وظیفه '{task.title}' بیش از ۳۰ دقیقه تأخیر دارد و نیازمند پیگیری فوری است.",
            )
        return len(overdue_tasks)
    finally:
        db.close()
