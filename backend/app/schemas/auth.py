from typing import Annotated, Optional
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr

from app.models.domain import UserRole


def validate_bcrypt_length(password: str) -> str:
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password exceeds bcrypt's 72-byte limit.")
    return password


RegistrationPassword = Annotated[
    str, Field(min_length=8, max_length=72), AfterValidator(validate_bcrypt_length)
]


class UserRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: RegistrationPassword
    role: UserRole
    full_name: str = Field(..., min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=32)
    manager_registration_code: SecretStr | None = Field(default=None, max_length=256)


class UserLoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: Annotated[str, Field(min_length=1, max_length=72), AfterValidator(validate_bcrypt_length)]


class UserResponse(BaseModel):
    id: int
    username: str
    role: UserRole
    full_name: str
    phone: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole
    user: UserResponse
