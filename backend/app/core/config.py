from secrets import token_urlsafe

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Smart Home Care & Elderly Care Ecosystem"
    API_V1_PREFIX: str = "/api"
    DATABASE_URL: str = "sqlite:///./homecare.db"

    JWT_SECRET_KEY: str = Field(default_factory=lambda: token_urlsafe(48), min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    BCRYPT_ROUNDS: int = 12
    MAX_FAILED_LOGIN_ATTEMPTS: int = 5
    LOCKOUT_DURATION_MINUTES: int = 15
    MANAGER_REGISTRATION_CODE: SecretStr | None = Field(default=None, min_length=32, max_length=256)
    CORS_ALLOWED_ORIGINS: list[str] = ["http://localhost:5173"]
    OVERDUE_TASK_MONITOR_ENABLED: bool = False

    AI_SERVICE_AVAILABLE: bool = True

    model_config = SettingsConfigDict(env_file=".env", hide_input_in_errors=True)


settings = Settings()
