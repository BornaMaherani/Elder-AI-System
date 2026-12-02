from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models.domain import CareContact, TaskStatus, TaskStatusEvent, UserRole
from test_database import binding, register_and_login


@pytest.fixture
def api(binding):
    with TestClient(app) as client:
        yield client


def assert_status(response, code):
    assert response.status_code == code, response.text
    return response.json() if response.content else None


def profile(client, family, **fields):
    return assert_status(client.post("/api/profiles", headers=family, json={
        "full_name": "Fictional Recipient",
        "age": 78,
        "contacts": [{"full_name": "Fictional Contact", "phone": "+1 (202) 555-0101"}],
        **fields,
    }), 201)


def test_profiles_and_contacts(api, binding):
    _, owner = register_and_login(api, "profile_owner", UserRole.FAMILY)
    _, stranger = register_and_login(api, "profile_stranger", UserRole.FAMILY)
    _, manager = register_and_login(api, "profile_manager", UserRole.CENTER_MANAGER)
    path = "/api/profiles"
    base = {"full_name": "Synthetic Person", "age": 80}
    for fields in ({}, {"contacts": []}, {"emergency_contacts": "نام مخاطب"}, {"age": -1}):
        assert_status(api.post(path, headers=owner, json={**base, **fields}), 422)
    assert_status(api.post(path, headers=manager, json={**base, "emergency_contacts": "2025550101"}), 403)
    assert_status(api.get(path), 401)
    assert_status(api.get(path, headers={"Authorization": "Bearer invalid"}), 401)
    assert assert_status(api.get(path, headers=owner), 200) == []

    record = profile(api, owner, required_activities="Walking", care_needs="Coordination")
    uri = f"{path}/{record['id']}"
    contacts = f"{uri}/contacts"
    original = record["contacts"][0]
    assert original["phone"] == "+12025550101"
    assert [record["id"]] == [item["id"] for item in assert_status(api.get(path, headers=owner), 200)]
    assert assert_status(api.get(path, headers=stranger), 200) == []
    assert_status(api.patch(uri, headers=owner, json={"family_user_id": 999}), 422)
    assert_status(api.patch(uri, headers=stranger, json={"age": 75}), 403)
    assert_status(api.get(uri, headers=stranger), 403)
    assert_status(api.get(contacts, headers=stranger), 403)
    assert_status(api.post(contacts, headers=stranger, json={"phone": "2025550102"}), 403)
    assert_status(api.post(contacts, headers=owner, json={"phone": "short"}), 422)
    assert_status(api.delete(f"{contacts}/{original['id']}", headers=owner), 409)

    other = assert_status(api.post(contacts, headers=owner, json={
        "phone": "۲۰۲۵۵۵۰۱۰۲", "relationship_to_recipient": "Relative", "contact_type": "emergency",
    }), 201)
    assert other["phone"] == "2025550102"
    other_path = f"{contacts}/{other['id']}"
    assert_status(api.patch(other_path, headers=stranger, json={"phone": "2025550103"}), 403)
    assert_status(api.delete(other_path, headers=stranger), 403)
    assert_status(api.patch(other_path, headers=owner, json={"phone": None}), 422)
    assert_status(api.patch(other_path, headers=owner, json={"phone": "2025550103"}), 200)
    assert_status(api.delete(f"{contacts}/{original['id']}", headers=owner), 204)
    assert_status(api.patch(uri, headers=owner, json={"emergency_contacts": "invalid"}), 422)
    assert_status(api.patch(uri, headers=owner, json={"daily_routine": "Breakfast at home"}), 200)
    saved = assert_status(api.get(uri, headers=owner), 200)
    assert saved["daily_routine"] == "Breakfast at home"
    assert saved["care_needs"] == "Coordination" and saved["required_activities"] == "Walking"
    assert [contact["phone"] for contact in saved["contacts"]] == ["2025550103"]
    assert saved["emergency_contacts"] == "2025550103"
    _, sessions = binding
    with sessions() as db:
        assert db.scalars(select(CareContact.phone)).all() == ["2025550103"]


def test_concurrent_contact_removals_keep_one_number(api):
    _, owner = register_and_login(api, "concurrent_owner", UserRole.FAMILY)
    record = profile(api, owner, contacts=[
        {"phone": "2025550104"}, {"phone": "2025550105"},
    ])
    url = f"/api/profiles/{record['id']}/contacts"
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(
            lambda contact: api.delete(f"{url}/{contact['id']}", headers=owner).status_code,
            record["contacts"],
        ))
    assert sorted(statuses) == [204, 409]
    assert len(assert_status(api.get(url, headers=owner), 200)) == 1


def exercise_acceptance(client):
    family_id, family = register_and_login(client, "care_family", UserRole.FAMILY)
    _, other_family = register_and_login(client, "care_other_family", UserRole.FAMILY)
    caregiver_id, caregiver = register_and_login(client, "care_caregiver", UserRole.CAREGIVER)
    _, other_caregiver = register_and_login(client, "care_other_carer", UserRole.CAREGIVER)
    manager_id, manager = register_and_login(client, "care_supervisor", UserRole.CENTER_MANAGER)

    assert_status(client.get("/health/db"), 200)
    record = profile(client, family, care_needs="Walking support", daily_routine="Breakfast")
    assert record["family_user_id"] == family_id
    recipient_id = record["id"]
    profile_path = f"/api/profiles/{recipient_id}"
    contacts_path = f"{profile_path}/contacts"
    daily_report = {"recipient_id": recipient_id, "report_text": "Synthetic care report"}
    assert len(assert_status(client.get(contacts_path, headers=family), 200)) == 1
    assert_status(client.patch(profile_path, headers=family, json={"required_activities": "Walk"}), 200)
    assert_status(client.get(f"{profile_path}/care", headers=caregiver), 403)
    assert_status(client.post("/api/daily-reports", headers=caregiver, json=daily_report), 403)
    assert_status(client.post("/api/tasks", headers=caregiver, json={
        "recipient_id": recipient_id, "assigned_caregiver_id": caregiver_id,
        "title": "Synthetic medication", "task_type": "medication",
        "due_time": "2020-12-01T22:30:00Z",
    }), 403)
    report_path = f"{profile_path}/tasks/summary"
    assert assert_status(client.get(report_path, headers=family), 200)["total"] == 0

    assert_status(client.post("/api/center/caregivers", headers=manager, json={
        "user_id": caregiver_id, "skills": "Elderly care", "experience_years": 2,
        "approx_zone": "Example area", "available_slots": "Example morning",
    }), 201)
    request = assert_status(client.post("/api/care-requests", headers=family, json={
        "recipient_id": recipient_id, "caregiver_user_id": caregiver_id, "scheduled_slot": "Morning",
    }), 201)
    assert_status(client.get(f"{profile_path}/care", headers=caregiver), 403)
    accepted = assert_status(client.put(
        f"/api/care-requests/{request['id']}/accept", headers=caregiver,
    ), 200)
    assert accepted["status"] == "Confirmed"
    care_info = assert_status(client.get(f"{profile_path}/care", headers=caregiver), 200)
    assert care_info["required_activities"] == "Walk"
    assert set(care_info).isdisjoint({"contacts", "emergency_contacts", "family_user_id"})
    assert_status(client.post("/api/daily-reports", headers=other_caregiver, json=daily_report), 403)
    assert_status(client.post("/api/daily-reports", headers=caregiver, json=daily_report), 201)

    # 22:30 UTC is already the following calendar day in Tehran.
    walking_due = "2020-12-01T22:30:00Z"
    next_due = "2020-12-02T00:00:00+00:00"
    task_path = "/api/tasks"
    common = {
        "recipient_id": recipient_id, "assigned_caregiver_id": caregiver_id,
        "title": "Synthetic activity", "task_type": "walk", "due_time": walking_due,
    }

    def create_task(headers, **fields):
        task = assert_status(client.post(task_path, headers=headers, json={**common, **fields}), 201)
        assert task["status"] == "Pending"
        assert task["last_updated_at"] is None
        return task

    walking = create_task(family)
    meal = create_task(family, task_type="meal", due_time=next_due)
    medication = create_task(
        family, task_type="medication", due_time=next_due, title="Medication reminder",
        medication_name="Fictional medicine A", instructions="Use the recorded instructions.",
    )
    warning = medication["scheduling_warning"]
    assert warning["code"] == "RESPONSIBLE_TIME_CONFLICT" and set(warning) == {"code", "message"}
    assert walking["scheduling_warning"] is None
    assert create_task(family, task_type="visit", assigned_caregiver_id=family_id)["scheduling_warning"] is None
    pending = create_task(
        family, task_type="routine", priority="Important",
        due_time=(datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
    )
    assert_status(client.patch(f"{task_path}/{pending['id']}/status", headers=family,
                              json={"status": "Missed"}), 409)
    addressed = create_task(
        caregiver, task_type="medication", title="Fictional medicine B",
        due_time="2020-12-03T08:00:00Z",
    )
    assert addressed["medication_name"] == "Fictional medicine B"
    assert_status(client.patch(f"{task_path}/{addressed['id']}", headers=caregiver, json={
        "medication_name": "Fictional medicine C", "instructions": "Check the existing note.",
    }), 200)
    assert_status(client.patch(f"{task_path}/{walking['id']}", headers=caregiver,
                              json={"title": "Caregiver cannot edit walking"}), 403)
    patched = assert_status(client.patch(f"{task_path}/{walking['id']}", headers=family, json={
        "title": "Evening walk", "due_time": walking_due,
    }), 200)
    assert patched["scheduling_warning"] is None
    assert assert_status(client.patch(f"{task_path}/{walking['id']}", headers=family,
                                      json={"due_time": next_due}), 200)["scheduling_warning"]["code"]

    for field in ("assigned_caregiver_id", "due_time"):
        assert_status(client.post(task_path, headers=family, json={k: v for k, v in common.items() if k != field}), 422)
    for fields in (
        {"priority": "Urgent"}, {"task_type": "invalid"}, {"due_time": "2020-12-02"},
        {"due_time": "invalid"}, {"status": "Completed"}, {"task_type": "medication", "medication_name": " "},
    ):
        assert_status(client.post(task_path, headers=family, json={**common, **fields}), 422)
    for fields, code in (
        ({"assigned_caregiver_id": 99999}, 404), ({"recipient_id": 99999}, 404),
        ({"assigned_caregiver_id": manager_id}, 403),
    ):
        assert_status(client.post(task_path, headers=family, json={**common, **fields}), code)
    assert_status(client.post(task_path, headers=other_caregiver, json={**common, "task_type": "medication"}), 403)
    assert_status(client.patch(f"{task_path}/{medication['id']}", headers=other_caregiver,
                              json={"medication_name": "Unauthorized"}), 403)
    assert_status(client.patch(f"{task_path}/{medication['id']}", headers=caregiver,
                              json={"assigned_caregiver_id": family_id}), 403)

    assigned = assert_status(client.get(f"{task_path}/assigned", headers=caregiver), 200)
    assert len(assigned) == 5 and all(task["assigned_caregiver_id"] == caregiver_id for task in assigned)
    day = assert_status(client.get(f"{profile_path}/tasks", headers=family, params={"date": "2020-12-02"}), 200)
    assert len(day) == 4 and [task["due_time"] for task in day] == sorted(task["due_time"] for task in day)
    assert len(assert_status(client.get(f"{profile_path}/tasks", headers=caregiver,
                                       params={"date_from": "2020-12-02", "date_to": "2020-12-03"}), 200)) == 4
    assert_status(client.get(f"{profile_path}/tasks", headers=family,
                             params={"date_from": "2020-12-03", "date_to": "2020-12-02"}), 422)

    def set_status(task, headers, value):
        return assert_status(client.patch(f"{task_path}/{task['id']}/status", headers=headers,
                                          json={"status": value}), 200)

    done = set_status(walking, caregiver, "Completed")
    assert done["last_updated_by_id"] == caregiver_id and done["last_updated_at"].endswith("Z")
    assert set_status(meal, caregiver, "Needs Follow-up")["status"] == "Needs Follow-up"
    assert set_status(medication, family, "Missed")["last_updated_by_id"] == family_id
    set_status(medication, family, "Completed")
    set_status(medication, family, "Missed")
    assert_status(client.patch(f"{task_path}/{walking['id']}/status", headers=caregiver,
                              json={"status": "bad"}), 422)
    result = assert_status(client.get(report_path, headers=family), 200)
    assert {key: value for key, value in result.items() if key != "items"} == {
        "total": 6, "completed": 1, "not_completed": 4, "pending": 3, "missed": 1,
        "needs_follow_up": 1,
    }
    assert len({item["id"] for item in result["items"]}) == result["total"]
    filtered = assert_status(client.get(report_path, headers=family,
                                       params={"date": "2020-12-02", "status": "Missed"}), 200)
    assert filtered["total"] == 1 and filtered["items"][0]["id"] == medication["id"]
    persisted = assert_status(client.get(f"{task_path}/{medication['id']}", headers=family), 200)
    assert persisted["medication_name"] == "Fictional medicine A" and persisted["status"] == "Missed"

    for url in (profile_path, contacts_path, f"{profile_path}/tasks", report_path,
                f"{task_path}/{medication['id']}"):
        assert_status(client.get(url, headers=other_family), 403)
    for url in (f"{profile_path}/care", f"{profile_path}/tasks", f"{task_path}/{walking['id']}"):
        assert_status(client.get(url, headers=other_caregiver), 403)
    assert_status(client.patch(f"{task_path}/{walking['id']}/status", headers=other_caregiver,
                              json={"status": "Missed"}), 403)
    assert_status(client.get("/api/center/analytics-report", headers=manager), 200)
    return medication["id"], result


def test_complete_workflow_on_migrated_database(api, binding):
    task_id, _ = exercise_acceptance(api)
    _, sessions = binding
    with sessions() as db:
        records = db.scalars(select(TaskStatusEvent).where(
            TaskStatusEvent.task_id == task_id,
        ).order_by(TaskStatusEvent.id)).all()
        assert [event.status for event in records] == [
            TaskStatus.MISSED, TaskStatus.COMPLETED, TaskStatus.MISSED,
        ]
        assert all(event.changed_by_user_id and event.changed_at.tzinfo for event in records)
