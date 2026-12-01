from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Smart Home Care & Elderly Care Ecosystem"
    API_V1_PREFIX: str = "/api"
    DATABASE_URL: str = "sqlite:///./homecare.db"

    JWT_SECRET_KEY: str = "CHANGE_ME_IN_PRODUCTION_32_CHAR_SECRET_KEY"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    BCRYPT_ROUNDS: int = 12
    MAX_FAILED_LOGIN_ATTEMPTS: int = 5
    LOCKOUT_DURATION_MINUTES: int = 15

    AI_SERVICE_AVAILABLE: bool = True

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()
