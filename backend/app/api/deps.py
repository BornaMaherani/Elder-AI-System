from typing import Callable, Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.database import get_db
from app.models.domain import User, UserRole
from app.repositories.care_repo import CareRepository
from app.repositories.user_repo import UserRepository
from app.services.adapters.ai_adapter import MockAIAdapter
from app.services.auth_service import AuthService
from app.services.care_service import CareCoordinationService
from app.services.scheduler_service import notif_singleton

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="توکن احراز هویت ارسال نشده است.",
        )
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="توکن نشست نامعتبر یا منقضی شده است.",
        ) from exc

    user = UserRepository(db).get_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="کاربر یافت نشد.",
        )
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    def _role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"نقش '{current_user.role.value}' مجوز دسترسی به این منبع را ندارد.",
            )
        return current_user

    return _role_checker


def get_auth_service(db: Session = Depends(get_db)) -> AuthService:
    return AuthService(UserRepository(db))


def get_care_service(db: Session = Depends(get_db)) -> CareCoordinationService:
    return CareCoordinationService(
        CareRepository(db), MockAIAdapter(), notif_singleton, UserRepository(db)
    )
