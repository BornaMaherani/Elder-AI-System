from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db import database
from app.main import app
from app.models.domain import Base, TaskStatus, TaskStatusEvent, UserRole
from app.services import scheduler_service


@pytest.fixture
def binding(monkeypatch):
    with NamedTemporaryFile(suffix=".db", delete=False) as handle:
        path = Path(handle.name)
    engine = database.build_engine(f"sqlite:///{path.as_posix()}")
    sessions = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessions)
    monkeypatch.setattr(scheduler_service, "SessionLocal", sessions)
    try:
        yield engine, sessions
    finally:
        engine.dispose()
        path.unlink(missing_ok=True)


def register_and_login(client, username, role):
    data = {"username": username, "password": "Synthetic123!"}
    registration_data = {**data, "role": role.value, "full_name": "Test User"}
    if role == UserRole.CENTER_MANAGER:
        registration_data["manager_registration_code"] = settings.MANAGER_REGISTRATION_CODE.get_secret_value()
    registration = client.post("/api/auth/register", json=registration_data)
    assert registration.status_code == 201, registration.text
    login = client.post("/api/auth/login", json=data)
    assert login.status_code == 200, login.text
    return registration.json()["id"], {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_existing_kan23_database_is_upgraded_in_place(binding):
    engine, _ = binding
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "kan23_base")
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE alembic_version")
        conn.execute(text("""
            INSERT INTO users (username, password_hash, role, full_name, failed_login_attempts, created_at)
            VALUES ('family_legacy', 'fixture', 'FAMILY', 'Legacy Family', 0, '2026-12-01 09:00:00'),
                   ('carer_legacy', 'fixture', 'CAREGIVER', 'Legacy Carer', 0, '2026-12-01 09:00:00')
        """))
        conn.execute(text("""
            INSERT INTO care_recipients (family_user_id, full_name, age, emergency_contacts, created_at)
            VALUES (1, 'Legacy Recipient', 80, 'Old contact: ۲۰۲-۵۵۵-۰۱۰۰', '2026-12-01 09:00:00'),
                   (1, 'Legacy Missing Phone', 81, 'Unstructured notes', '2026-12-01 09:00:00')
        """))
        conn.execute(text("""
            INSERT INTO daily_tasks
                (recipient_id, assigned_caregiver_id, title, task_type, due_time, priority, status,
                 delay_alert_sent, last_updated_at, last_updated_by_id)
            VALUES (1, 2, 'Legacy medication', 'medication', '2026-12-02 09:00:00', 'NORMAL', 'COMPLETED', 0,
                    '2026-12-02 10:00:00', 2)
        """))
    command.upgrade(config, "head")
    command.upgrade(config, "head")
    command.check(config)
    assert set(inspect(engine).get_table_names()) - {"alembic_version"} == set(Base.metadata.tables)
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT username FROM users WHERE id=1")) == "family_legacy"
        assert conn.execute(text(
            "SELECT status, changed_by_user_id FROM task_status_events"
        )).one() == ("COMPLETED", 2)
        assert conn.execute(text(
            "SELECT recipient_id, phone, contact_type FROM care_contacts"
        )).one() == (1, "2025550100", "emergency")
        assert conn.scalar(text("SELECT medication_name FROM daily_tasks WHERE id=1")) == "Legacy medication"
        assert conn.scalar(text(
            "SELECT emergency_contacts FROM care_recipients WHERE id=2"
        )) == "Unstructured notes"


def test_migrated_app_preserves_routes_and_enforces_calendar_constraints(binding):
    engine, sessions = binding
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/health/db").json() == {"status": "ok"}
        _, family = register_and_login(client, "schedule_family", UserRole.FAMILY)
        _, second_family = register_and_login(client, "another_family", UserRole.FAMILY)
        caregiver_id, caregiver = register_and_login(client, "schedule_carer", UserRole.CAREGIVER)
        _, manager = register_and_login(client, "schedule_manager", UserRole.CENTER_MANAGER)
        response = client.post("/api/center/caregivers", headers=manager, json={
            "user_id": caregiver_id, "skills": "Elder care", "experience_years": 2,
            "approx_zone": "Example area", "available_slots": "Monday morning, Monday afternoon",
        })
        assert response.status_code == 201, response.text
        response = client.post("/api/profiles", headers=family, json={
            "full_name": "Test Recipient", "age": 78, "emergency_contacts": "0000000000",
        })
        assert response.status_code == 201, response.text
        recipient = response.json()["id"]
        assert client.get(f"/api/profiles/{recipient}", headers=second_family).status_code == 403

        payload = {"recipient_id": recipient, "caregiver_user_id": caregiver_id}

        def submit(label: str, **window):
            res = client.post("/api/care-requests", headers=family, json={
                **payload, "scheduled_slot": label, **window,
            })
            assert res.status_code == 201, res.text
            assert res.json()["status"] == "Submitted"
            return res.json()["id"]

        first = submit("Morning visit", starts_at="2026-12-02T09:00:00+03:30",
                       ends_at="2026-12-02T11:00:00+03:30")
        conflict = submit("Another label", starts_at="2026-12-02T06:00:00Z",
                          ends_at="2026-12-02T07:00:00Z")
        adjacent = submit("Next visit", starts_at="2026-12-02T07:30:00Z",
                          ends_at="2026-12-02T08:30:00Z")
        legacy = submit("Monday afternoon")
        same_legacy_slot = submit("Monday afternoon")
        for request_id in (first, adjacent, legacy):
            accepted = client.put(f"/api/care-requests/{request_id}/accept", headers=caregiver)
            assert accepted.status_code == 200, accepted.text
            assert accepted.json()["status"] == "Confirmed"
        for request_id in (conflict, same_legacy_slot):
            assert client.put(
                f"/api/care-requests/{request_id}/accept", headers=caregiver,
            ).status_code == 409

        response = client.post("/api/tasks", headers=family, json={
            "recipient_id": recipient, "assigned_caregiver_id": caregiver_id,
            "title": "Walk", "task_type": "walk", "due_time": "2020-12-02T09:00:00Z",
        })
        assert response.status_code == 201, response.text
        task_id = response.json()["id"]
        done = client.patch(f"/api/tasks/{task_id}/status", headers=caregiver, json={
            "status": "Completed",
        })
        assert done.status_code == 200, done.text
        with sessions() as db:
            event = db.scalar(select(TaskStatusEvent))
            assert event.status == TaskStatus.COMPLETED
            assert event.changed_by_user_id == caregiver_id
            assert event.changed_at.tzinfo is not None
        with pytest.raises(IntegrityError, match="Service request family does not own"):
            with engine.begin() as conn:
                conn.execute(text(
                    "UPDATE service_requests SET family_user_id=:id WHERE id=:request"
                ), {"id": caregiver_id, "request": first})


def test_parallel_failed_logins_apply_the_account_lock(binding):
    with TestClient(app) as client:
        register_and_login(client, "concurrent_login", UserRole.FAMILY)
        credentials = {"username": "concurrent_login", "password": "Incorrect-password"}

        def attempt(_index):
            return client.post("/api/auth/login", json=credentials).status_code

        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(attempt, range(6)))
        assert sorted(results) == [401] * 5 + [423]
        assert client.post("/api/auth/login", json={
            **credentials, "password": "Synthetic123!",
        }).status_code == 423
