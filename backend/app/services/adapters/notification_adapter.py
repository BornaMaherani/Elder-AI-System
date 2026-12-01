import logging
from abc import ABC, abstractmethod
from typing import Dict, List

logger = logging.getLogger("homecare.notifications")


class NotificationAdapter(ABC):
    @abstractmethod
    def send_alert(self, recipient_contact: str, title: str, message: str) -> bool:
        pass


class MockNotificationAdapter(NotificationAdapter):
    def __init__(self) -> None:
        self.sent_messages: List[Dict[str, str]] = []

    def send_alert(self, recipient_contact: str, title: str, message: str) -> bool:
        record = {"to": recipient_contact, "title": title, "message": message}
        self.sent_messages.append(record)
        logger.warning("[URGENT NOTIFICATION] To=%s | %s: %s", recipient_contact, title, message)
        return True
