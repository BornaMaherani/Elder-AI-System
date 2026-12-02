from typing import Optional
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.domain import SecurityAuditLog, User, UserRole


class DuplicateUsername(Exception):
    pass


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_username(self, username: str) -> Optional[User]:
        return self.db.scalar(select(User).where(User.username == username))

    def lock_for_login(self, username: str) -> Optional[User]:
        if self.db.get_bind().dialect.name == "sqlite":
            # A write lock serializes changes to the counter before reading it.
            self.db.execute(
                update(User).where(User.username == username)
                .values(failed_login_attempts=User.failed_login_attempts)
                .execution_options(synchronize_session=False)
            )
        return self.db.scalar(select(User).where(User.username == username).with_for_update())

    def get_by_id(self, user_id: int) -> Optional[User]:
        return self.db.scalar(select(User).where(User.id == user_id))

    def create(
        self,
        username: str,
        password_hash: str,
        role: UserRole,
        full_name: str,
        phone: Optional[str],
    ) -> User:
        user = User(
            username=username,
            password_hash=password_hash,
            role=role,
            full_name=full_name,
            phone=phone,
        )
        self.db.add(user)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if self.get_by_username(username) is not None:
                raise DuplicateUsername from exc
            raise
        self.db.refresh(user)
        return user

    def save(self, user: User) -> User:
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def log_security_event(self, username: Optional[str], event_type: str, details: str) -> None:
        entry = SecurityAuditLog(username=username, event_type=event_type, details=details)
        self.db.add(entry)
        self.db.commit()
