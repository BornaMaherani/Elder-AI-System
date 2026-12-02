from secrets import token_urlsafe

import pytest
from pydantic import SecretStr

from app.core.config import settings


@pytest.fixture(autouse=True)
def allow_synthetic_manager_registration(monkeypatch):
    monkeypatch.setattr(settings, "MANAGER_REGISTRATION_CODE", SecretStr(token_urlsafe(32)))
