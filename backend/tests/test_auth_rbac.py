import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import verify_password
from app.db.database import Base, get_db
from app.main import app
from app.models.domain import User

test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def setup_clean_db():
    app.dependency_overrides[get_db] = override_get_db
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)
    app.dependency_overrides.clear()


client = TestClient(app)


def register_user(username: str, password: str, role: str, full_name: str):
    return client.post(
        "/api/auth/register",
        json={
            "username": username,
            "password": password,
            "role": role,
            "full_name": full_name,
            "phone": "09120000000",
        },
    )


def login_user(username: str, password: str):
    return client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )


def test_secure_registration_and_bcrypt_cost_factor():
    res = register_user("sara_family", "StrongPass123!", "family", "سارا احمدی")
    assert res.status_code == 201
    assert res.json()["role"] == "family"

    db = TestingSessionLocal()
    user = db.query(User).filter(User.username == "sara_family").first()
    assert user is not None
    assert user.password_hash != "StrongPass123!"
    assert user.password_hash.startswith("$2b$12$")
    assert verify_password("StrongPass123!", user.password_hash)
    db.close()


def test_invalid_login_and_lockout_after_five_failures():
    register_user("ali_caregiver", "ValidPass99!", "caregiver", "علی رضایی")

    for _ in range(5):
        bad = login_user("ali_caregiver", "WrongPassword!")
        assert bad.status_code == 401

    locked = login_user("ali_caregiver", "WrongPassword!")
    assert locked.status_code == 423

    during_lock = login_user("ali_caregiver", "ValidPass99!")
    assert during_lock.status_code == 423


def test_server_side_rbac_enforcement_across_all_three_roles():
    register_user("fam_user", "Pass1234!", "family", "خانواده نمونه")
    register_user("cg_user", "Pass1234!", "caregiver", "مراقب نمونه")
    register_user("mgr_user", "Pass1234!", "center_manager", "مسئول مرکز")

    fam_token = login_user("fam_user", "Pass1234!").json()["access_token"]
    cg_token = login_user("cg_user", "Pass1234!").json()["access_token"]
    mgr_token = login_user("mgr_user", "Pass1234!").json()["access_token"]

    assert client.get("/api/center/analytics-report").status_code == 401
    assert client.get("/api/center/analytics-report", headers={"Authorization": f"Bearer {fam_token}"}).status_code == 403
    assert client.get("/api/center/analytics-report", headers={"Authorization": f"Bearer {cg_token}"}).status_code == 403
    assert client.get("/api/center/analytics-report", headers={"Authorization": f"Bearer {mgr_token}"}).status_code == 200

    profile_payload = {
        "full_name": "حسین کریمی",
        "age": 78,
        "care_needs": "پایش فشار خون",
        "daily_routine": "پیاده‌روی صبح",
        "emergency_contacts": "09121112233",
    }
    assert client.post("/api/profiles", json=profile_payload, headers={"Authorization": f"Bearer {cg_token}"}).status_code == 403
    assert client.post("/api/profiles", json=profile_payload, headers={"Authorization": f"Bearer {mgr_token}"}).status_code == 403


def test_horizontal_idor_prevention_between_families():
    register_user("family_a", "Pass1234!", "family", "خانواده الف")
    register_user("family_b", "Pass1234!", "family", "خانواده ب")

    token_a = login_user("family_a", "Pass1234!").json()["access_token"]
    token_b = login_user("family_b", "Pass1234!").json()["access_token"]

    created = client.post(
        "/api/profiles",
        json={"full_name": "مریم تهرانی", "age": 81, "emergency_contacts": "09129998877"},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert created.status_code == 201
    recipient_id = created.json()["id"]

    idor_attempt = client.get(
        f"/api/profiles/{recipient_id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert idor_attempt.status_code == 403
