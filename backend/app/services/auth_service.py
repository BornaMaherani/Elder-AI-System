from datetime import datetime, timedelta, timezone
from secrets import compare_digest

from fastapi import HTTPException, status

from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models.domain import UserRole
from app.repositories.user_repo import DuplicateUsername, UserRepository
from app.schemas.auth import TokenResponse, UserLoginRequest, UserRegisterRequest, UserResponse


class AuthService:
    def __init__(self, user_repo: UserRepository):
        self.user_repo = user_repo

    def register(self, payload: UserRegisterRequest) -> UserResponse:
        if payload.role == UserRole.CENTER_MANAGER:
            expected = settings.MANAGER_REGISTRATION_CODE
            supplied = payload.manager_registration_code
            if expected is None or supplied is None or not compare_digest(
                expected.get_secret_value().encode(), supplied.get_secret_value().encode()
            ):
                raise HTTPException(403, "برای ساخت حساب مسئول مرکز، کد معتبر ثبت‌نام لازم است.")

        try:
            user = self.user_repo.create(
                username=payload.username,
                password_hash=hash_password(payload.password),
                role=payload.role,
                full_name=payload.full_name,
                phone=payload.phone,
            )
        except DuplicateUsername as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="نام کاربری قبلاً ثبت شده است.",
            ) from exc
        return UserResponse.model_validate(user)

    def login(self, payload: UserLoginRequest) -> TokenResponse:
        user = self.user_repo.lock_for_login(payload.username)
        if not user:
            self.user_repo.log_security_event(
                payload.username, "LOGIN_FAILED_UNKNOWN_USER", "Unknown username login attempt."
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="نام کاربری یا رمز عبور معتبر نیست.",
            )

        now = datetime.now(timezone.utc)
        if user.locked_until is not None:
            locked_until = (
                user.locked_until.replace(tzinfo=timezone.utc)
                if user.locked_until.tzinfo is None
                else user.locked_until
            )
            if now < locked_until:
                self.user_repo.log_security_event(
                    user.username, "LOGIN_BLOCKED_LOCKED", "Attempt while account temporarily locked."
                )
                raise HTTPException(
                    status_code=status.HTTP_423_LOCKED,
                    detail="حساب کاربری به دلیل تلاش‌های ناموفق مکرر به مدت ۱۵ دقیقه قفل شده است.",
                )
            user.locked_until = None
            user.failed_login_attempts = 0

        if not verify_password(payload.password, user.password_hash):
            user.failed_login_attempts += 1
            if user.failed_login_attempts > settings.MAX_FAILED_LOGIN_ATTEMPTS:
                user.locked_until = now + timedelta(minutes=settings.LOCKOUT_DURATION_MINUTES)
                self.user_repo.save(user)
                self.user_repo.log_security_event(
                    user.username,
                    "ACCOUNT_LOCKED",
                    f"Locked for {settings.LOCKOUT_DURATION_MINUTES}m after >{settings.MAX_FAILED_LOGIN_ATTEMPTS} failed attempts.",
                )
                raise HTTPException(
                    status_code=status.HTTP_423_LOCKED,
                    detail="حساب کاربری به دلیل بیش از ۵ تلاش ناموفق به مدت ۱۵ دقیقه قفل شد.",
                )

            self.user_repo.save(user)
            self.user_repo.log_security_event(
                user.username,
                "LOGIN_FAILED_BAD_PASSWORD",
                f"Failed attempt {user.failed_login_attempts}/{settings.MAX_FAILED_LOGIN_ATTEMPTS}.",
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="نام کاربری یا رمز عبور معتبر نیست.",
            )

        user.failed_login_attempts = 0
        user.locked_until = None
        self.user_repo.save(user)

        token = create_access_token(user_id=user.id, username=user.username, role=user.role.value)
        return TokenResponse(
            access_token=token,
            role=user.role,
            user=UserResponse.model_validate(user),
        )
