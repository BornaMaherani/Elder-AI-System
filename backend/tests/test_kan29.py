from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.security import verify_password
from app.main import app
from app.models.domain import CaregiverProfile, ServiceRequest, ServiceRequestStatus, User, UserRole
from test_database import binding, register_and_login


@pytest.fixture
def api(binding):
    with TestClient(app) as client:
        yield client


def assert_status(response, code):
    assert response.status_code == code, response.text
    return response.json() if response.content else None


def create_profile(client, family_headers, full_name="سالمند نمونه", age=79):
    return assert_status(
        client.post(
            "/api/profiles",
            headers=family_headers,
            json={
                "full_name": full_name,
                "age": age,
                "care_needs": "پایش روزانه و همراهی",
                "contacts": [{"full_name": "مخاطب نمونه", "phone": "09121112233"}],
            },
        ),
        201,
    )


def register_caregiver(
    client,
    manager_headers,
    *,
    username,
    full_name,
    skills,
    experience_years,
    approx_zone,
    available_slots,
    phone="09123334455",
    is_active=True,
    password="CaregiverPass123!",
):
    return assert_status(
        client.post(
            "/api/center/caregivers/register",
            headers=manager_headers,
            json={
                "username": username,
                "password": password,
                "full_name": full_name,
                "phone": phone,
                "skills": skills,
                "experience_years": experience_years,
                "approx_zone": approx_zone,
                "available_slots": available_slots,
                "is_active": is_active,
            },
        ),
        201,
    )


def login_headers(client, username, password="CaregiverPass123!"):
    res = assert_status(
        client.post("/api/auth/login", json={"username": username, "password": password}),
        200,
    )
    return {"Authorization": f"Bearer {res['access_token']}"}


def test_caregiver_registration_rolls_back_if_profile_insert_fails(binding):
    engine, sessions = binding
    with TestClient(app, raise_server_exceptions=False) as client:
        _, manager = register_and_login(client, "rollback_manager", UserRole.CENTER_MANAGER)
        with engine.begin() as conn:
            conn.exec_driver_sql("""
                CREATE TRIGGER reject_test_profile BEFORE INSERT ON caregiver_profiles
                BEGIN
                    SELECT RAISE(ABORT, 'Synthetic profile write failure');
                END
            """)
        payload = {
            "username": "rollback_caregiver", "password": "Synthetic123!",
            "full_name": "Test Caregiver", "skills": "Elder care", "experience_years": 2,
            "approx_zone": "Example area", "available_slots": "Monday morning",
        }
        endpoint = "/api/center/caregivers/register"
        assert client.post(endpoint, headers=manager, json=payload).status_code == 500
        with sessions() as session:
            assert session.scalar(select(User).where(User.username == payload["username"])) is None
            assert session.scalar(select(CaregiverProfile)) is None
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP TRIGGER reject_test_profile")
        assert client.post(endpoint, headers=manager, json=payload).status_code == 201


def test_center_manager_caregiver_management_and_auth_reuse(api, binding):
    family_id, family = register_and_login(api, "mgr_test_family", UserRole.FAMILY)
    existing_cg_id, existing_cg = register_and_login(api, "mgr_existing_cg", UserRole.CAREGIVER)
    manager_id, manager = register_and_login(api, "mgr_admin", UserRole.CENTER_MANAGER)

    # RBAC checks: unauthenticated and non-manager blocked
    assert_status(api.get("/api/center/caregivers"), 401)
    assert_status(api.get("/api/center/caregivers", headers=family), 403)
    assert_status(api.get("/api/center/caregivers", headers=existing_cg), 403)
    assert_status(
        api.post(
            "/api/center/caregivers/register",
            headers=family,
            json={
                "username": "blocked_cg",
                "password": "CaregiverPass123!",
                "full_name": "مراقب غیرمجاز",
                "skills": ["مراقبت سالمند"],
                "experience_years": 3,
                "approx_zone": "منطقه ونک",
                "available_slots": ["Monday 09:00-13:00"],
            },
        ),
        403,
    )

    # Atomic registration of a new caregiver account + profile reusing existing auth model
    registered = register_caregiver(
        api,
        manager,
        username="neda_carer",
        full_name="ندا رضایی",
        skills=["مراقبت سالمند", "یادآوری دارو", "مراقبت سالمند"],
        experience_years=6,
        approx_zone="منطقه ونک",
        available_slots=["Wednesday 14:00-18:00", "Friday 09:00-13:00"],
        phone="۰۹۱۲-۴۴۴-۵۵۶۶",
    )
    assert registered["username"] == "neda_carer"
    assert registered["phone"] == "09124445566"
    assert registered["skill_list"] == ["مراقبت سالمند", "یادآوری دارو"]
    assert registered["available_slot_list"] == ["Wednesday 14:00-18:00", "Friday 09:00-13:00"]
    assert registered["free_slot_list"] == ["Wednesday 14:00-18:00", "Friday 09:00-13:00"]
    assert registered["is_active"] is True
    assert "password_hash" not in registered

    # Verify Bcrypt cost-12 hash and login via existing /api/auth/login
    _, sessions = binding
    with sessions() as db:
        user = db.scalar(select(User).where(User.username == "neda_carer"))
        assert user is not None and user.role == UserRole.CAREGIVER
        assert user.password_hash.startswith("$2b$12$")
        assert verify_password("CaregiverPass123!", user.password_hash)

    neda_headers = login_headers(api, "neda_carer")
    me = assert_status(api.get("/api/auth/me", headers=neda_headers), 200)
    assert me["id"] == registered["user_id"] and me["role"] == "caregiver"

    # Duplicate username rejected with 409
    assert_status(
        api.post(
            "/api/center/caregivers/register",
            headers=manager,
            json={
                "username": "neda_carer",
                "password": "CaregiverPass123!",
                "full_name": "تکراری",
                "skills": "همراهی",
                "experience_years": 1,
                "approx_zone": "سعادت‌آباد",
                "available_slots": "Sunday morning",
            },
        ),
        409,
    )

    # Upsert profile validation: unknown user -> 404, non-caregiver user -> 400
    base_upsert = {
        "skills": "همراهی سالمند، پیاده‌روی",
        "experience_years": 3,
        "approx_zone": "منطقه جردن",
        "available_slots": "Saturday 08:00-12:00",
    }
    assert_status(api.post("/api/center/caregivers", headers=manager, json={**base_upsert, "user_id": 99999}), 404)
    assert_status(api.post("/api/center/caregivers", headers=manager, json={**base_upsert, "user_id": family_id}), 400)
    assert_status(api.post("/api/center/caregivers", headers=manager, json={**base_upsert, "user_id": manager_id}), 400)

    attached = assert_status(
        api.post("/api/center/caregivers", headers=manager, json={**base_upsert, "user_id": existing_cg_id}),
        201,
    )
    assert attached["user_id"] == existing_cg_id
    assert attached["skill_list"] == ["همراهی سالمند", "پیاده‌روی"]

    # List, detail, partial update, availability management
    all_caregivers = assert_status(api.get("/api/center/caregivers", headers=manager), 200)
    assert {c["user_id"] for c in all_caregivers} == {registered["user_id"], existing_cg_id}

    detail = assert_status(api.get(f"/api/center/caregivers/{registered['user_id']}", headers=manager), 200)
    assert detail["approx_zone"] == "منطقه ونک"
    assert_status(api.get("/api/center/caregivers/99999", headers=manager), 404)

    updated = assert_status(
        api.patch(
            f"/api/center/caregivers/{registered['user_id']}",
            headers=manager,
            json={
                "full_name": "ندا رضایی مقدم",
                "experience_years": 7,
                "skills": ["مراقبت سالمند", "فیزیوتراپی سبک"],
            },
        ),
        200,
    )
    assert updated["full_name"] == "ندا رضایی مقدم"
    assert updated["experience_years"] == 7
    assert updated["skill_list"] == ["مراقبت سالمند", "فیزیوتراپی سبک"]

    # Invalid update payloads rejected with 422
    for invalid in ({"full_name": None}, {"experience_years": -1}, {"phone": "bad"}, {"unknown": 1}):
        assert_status(
            api.patch(f"/api/center/caregivers/{registered['user_id']}", headers=manager, json=invalid),
            422,
        )

    # Manager availability and active flag management
    paused = assert_status(
        api.put(
            f"/api/center/caregivers/{registered['user_id']}/availability",
            headers=manager,
            json={"available_slots": ["Thursday 10:00-14:00"], "is_active": False},
        ),
        200,
    )
    assert paused["is_active"] is False
    assert paused["available_slot_list"] == ["Thursday 10:00-14:00"]

    active_only = assert_status(
        api.get("/api/center/caregivers", headers=manager, params={"is_active": True}),
        200,
    )
    assert [c["user_id"] for c in active_only] == [existing_cg_id]

    # Caregiver self profile & availability (cannot access another caregiver or toggle is_active)
    self_profile = assert_status(api.get("/api/caregivers/me", headers=neda_headers), 200)
    assert self_profile["user_id"] == registered["user_id"]
    assert_status(api.get(f"/api/caregivers/{existing_cg_id}", headers=neda_headers), 403)
    assert_status(
        api.put(
            "/api/caregivers/me/availability",
            headers=neda_headers,
            json={"available_slots": ["Monday 10:00-14:00"], "is_active": True},
        ),
        422,
    )
    self_avail = assert_status(
        api.put(
            "/api/caregivers/me/availability",
            headers=neda_headers,
            json={"available_slots": ["Monday 10:00-14:00", "Tuesday 14:00-18:00"]},
        ),
        200,
    )
    assert self_avail["available_slot_list"] == ["Monday 10:00-14:00", "Tuesday 14:00-18:00"]
    assert self_avail["is_active"] is False


def test_family_non_ai_caregiver_search_filtering_and_privacy(api):
    _, family = register_and_login(api, "search_family", UserRole.FAMILY)
    _, manager = register_and_login(api, "search_manager", UserRole.CENTER_MANAGER)

    cg1 = register_caregiver(
        api,
        manager,
        username="cg_vanak",
        full_name="مریم نادری",
        skills="مراقبت سالمند، یادآوری دارو",
        experience_years=8,
        approx_zone="ونک - شمال تهران",
        available_slots="Wednesday 14:00-18:00, Friday 09:00-13:00",
    )
    cg2 = register_caregiver(
        api,
        manager,
        username="cg_saadat",
        full_name="رضا کریمی",
        skills="پیاده‌روی، همراهی بیمار",
        experience_years=3,
        approx_zone="سعادت‌آباد",
        available_slots="Monday 08:00-12:00",
    )
    cg_inactive = register_caregiver(
        api,
        manager,
        username="cg_paused",
        full_name="سارا منتظری",
        skills="مراقبت سالمند",
        experience_years=10,
        approx_zone="ونک",
        available_slots="Wednesday 14:00-18:00",
        is_active=False,
    )

    cg1_headers = login_headers(api, "cg_vanak")
    # Caregiver role cannot browse all caregivers directory
    assert_status(api.get("/api/caregivers", headers=cg1_headers), 403)

    # Default family search returns active available caregivers, ordered by experience desc, without private phone/username
    listed = assert_status(api.get("/api/caregivers", headers=family), 200)
    assert [c["user_id"] for c in listed] == [cg1["user_id"], cg2["user_id"]]
    assert all("phone" not in c and "username" not in c for c in listed)

    # Filter by skill (including Arabic ي/ك normalization), zone, min_experience, slot, general q
    by_skill = assert_status(api.get("/api/caregivers", headers=family, params={"skill": "يادآوري دارو"}), 200)
    assert [c["user_id"] for c in by_skill] == [cg1["user_id"]]

    by_zone = assert_status(api.get("/api/caregivers", headers=family, params={"approx_zone": "ونك"}), 200)
    assert [c["user_id"] for c in by_zone] == [cg1["user_id"]]

    by_exp = assert_status(api.get("/api/caregivers", headers=family, params={"min_experience": 5}), 200)
    assert [c["user_id"] for c in by_exp] == [cg1["user_id"]]

    by_slot = assert_status(api.get("/api/caregivers", headers=family, params={"slot": "Monday 08:00-12:00"}), 200)
    assert [c["user_id"] for c in by_slot] == [cg2["user_id"]]

    by_q = assert_status(api.get("/api/caregivers", headers=family, params={"q": "کریمی"}), 200)
    assert [c["user_id"] for c in by_q] == [cg2["user_id"]]

    # Public detail endpoint omits private phone/username
    detail = assert_status(api.get(f"/api/caregivers/{cg1['user_id']}", headers=family), 200)
    assert detail["full_name"] == "مریم نادری"
    assert "phone" not in detail and "username" not in detail
    assert_status(api.get("/api/caregivers/99999", headers=family), 404)

    # Timed-window availability filtering + validation
    assert_status(
        api.get("/api/caregivers", headers=family, params={"starts_at": "2026-12-03T14:00:00+03:30"}),
        422,
    )
    assert_status(
        api.get(
            "/api/caregivers",
            headers=family,
            params={
                "starts_at": "2026-12-03T18:00:00+03:30",
                "ends_at": "2026-12-03T14:00:00+03:30",
            },
        ),
        422,
    )

    recipient = create_profile(api, family)
    # Submitting request to inactive caregiver fails with 400
    assert_status(
        api.post(
            "/api/care-requests",
            headers=family,
            json={
                "recipient_id": recipient["id"],
                "caregiver_user_id": cg_inactive["user_id"],
                "scheduled_slot": "Wednesday 14:00-18:00",
            },
        ),
        400,
    )

    # Confirm a timed booking for cg1 on 2026-12-03 14:00-18:00 +03:30
    req = assert_status(
        api.post(
            "/api/care-requests",
            headers=family,
            json={
                "recipient_id": recipient["id"],
                "caregiver_user_id": cg1["user_id"],
                "scheduled_slot": "Wednesday 14:00-18:00",
                "starts_at": "2026-12-03T14:00:00+03:30",
                "ends_at": "2026-12-03T18:00:00+03:30",
            },
        ),
        201,
    )
    assert_status(api.put(f"/api/care-requests/{req['id']}/accept", headers=cg1_headers), 200)

    # cg1 is now excluded for that booked slot AND for overlapping timed windows, but available for adjacent window
    assert assert_status(
        api.get("/api/caregivers", headers=family, params={"slot": "Wednesday 14:00-18:00"}),
        200,
    ) == []
    overlapping = assert_status(
        api.get(
            "/api/caregivers",
            headers=family,
            params={
                "starts_at": "2026-12-03T15:00:00+03:30",
                "ends_at": "2026-12-03T16:00:00+03:30",
            },
        ),
        200,
    )
    assert [c["user_id"] for c in overlapping] == [cg2["user_id"]]

    adjacent = assert_status(
        api.get(
            "/api/caregivers",
            headers=family,
            params={
                "starts_at": "2026-12-03T18:00:00+03:30",
                "ends_at": "2026-12-03T20:00:00+03:30",
            },
        ),
        200,
    )
    assert {c["user_id"] for c in adjacent} == {cg1["user_id"], cg2["user_id"]}


def test_complete_service_request_workflow_and_schedule_tracking(api, binding):
    family_id, family = register_and_login(api, "flow_family", UserRole.FAMILY)
    _, manager = register_and_login(api, "flow_manager", UserRole.CENTER_MANAGER)

    cg = register_caregiver(
        api,
        manager,
        username="flow_carer",
        full_name="زهرا محمدی",
        skills="مراقبت سالمند، یادآوری دارو",
        experience_years=5,
        approx_zone="منطقه ونک",
        available_slots="Wednesday 14:00-18:00, Friday 10:00-14:00",
    )
    cg_headers = login_headers(api, "flow_carer")
    recipient = create_profile(api, family, full_name="احمد حسینی", age=82)

    # 1. Family searches suitable caregivers without AI
    candidates = assert_status(
        api.get(
            "/api/caregivers",
            headers=family,
            params={"skill": "دارو", "approx_zone": "ونک", "slot": "Wednesday 14:00-18:00"},
        ),
        200,
    )
    assert len(candidates) == 1 and candidates[0]["user_id"] == cg["user_id"]

    # 2. Family submits service request
    created = assert_status(
        api.post(
            "/api/care-requests",
            headers=family,
            json={
                "recipient_id": recipient["id"],
                "caregiver_user_id": cg["user_id"],
                "scheduled_slot": "Wednesday 14:00-18:00",
                "starts_at": "2026-12-03T14:00:00+03:30",
                "ends_at": "2026-12-03T18:00:00+03:30",
                "notes": "نیاز به همراهی و یادآوری داروی عصر",
            },
        ),
        201,
    )
    req_id = created["id"]
    assert created["status"] == "Submitted"
    assert created["recipient_name"] == "احمد حسینی"
    assert created["caregiver_name"] == "زهرا محمدی"
    assert created["caregiver_approx_zone"] == "منطقه ونک"
    assert created["created_at"].endswith("Z") and created["updated_at"].endswith("Z")

    # 3. Family tracks own requests; caregiver sees assigned request; schedule is still empty
    fam_list = assert_status(api.get("/api/care-requests", headers=family), 200)
    assert [r["id"] for r in fam_list] == [req_id]
    cg_inbox = assert_status(
        api.get("/api/care-requests", headers=cg_headers, params={"status": "Submitted"}),
        200,
    )
    assert [r["id"] for r in cg_inbox] == [req_id]
    schedule_before = assert_status(api.get("/api/caregivers/me/schedule", headers=cg_headers), 200)
    assert schedule_before["scheduled_requests"] == []
    assert schedule_before["booked_slots"] == []
    assert schedule_before["free_slots"] == ["Wednesday 14:00-18:00", "Friday 10:00-14:00"]

    # 4. Caregiver accepts request -> Confirmed & locked in work schedule (BR-09, AC-03)
    accepted = assert_status(api.put(f"/api/care-requests/{req_id}/accept", headers=cg_headers), 200)
    assert accepted["status"] == "Confirmed"

    schedule_after = assert_status(api.get("/api/caregivers/me/schedule", headers=cg_headers), 200)
    assert len(schedule_after["scheduled_requests"]) == 1
    assert schedule_after["scheduled_requests"][0]["request_id"] == req_id
    assert schedule_after["scheduled_requests"][0]["status"] == "Confirmed"
    assert schedule_after["scheduled_requests"][0]["recipient_name"] == "احمد حسینی"
    assert schedule_after["booked_slots"] == ["Wednesday 14:00-18:00"]
    assert schedule_after["free_slots"] == ["Friday 10:00-14:00"]

    # Center manager monitors caregiver schedule & requests (FR-MGR-02)
    mgr_schedule = assert_status(
        api.get(f"/api/center/caregivers/{cg['user_id']}/schedule", headers=manager),
        200,
    )
    assert mgr_schedule["scheduled_requests"][0]["request_id"] == req_id
    assert_status(
        api.get("/api/caregivers/me/schedule", headers=cg_headers, params={"status": "Submitted"}),
        422,
    )

    # Duplicate submission for same slot (case-insensitive) or overlapping window blocked with 409
    assert_status(
        api.post(
            "/api/care-requests",
            headers=family,
            json={
                "recipient_id": recipient["id"],
                "caregiver_user_id": cg["user_id"],
                "scheduled_slot": "wednesday 14:00-18:00",
            },
        ),
        409,
    )
    assert_status(
        api.post(
            "/api/care-requests",
            headers=family,
            json={
                "recipient_id": recipient["id"],
                "caregiver_user_id": cg["user_id"],
                "scheduled_slot": "Wednesday overlap",
                "starts_at": "2026-12-03T16:00:00+03:30",
                "ends_at": "2026-12-03T19:00:00+03:30",
            },
        ),
        409,
    )

    # 5. Caregiver starts service (In Progress) -> completes service (Completed)
    in_progress = assert_status(
        api.patch(
            f"/api/care-requests/{req_id}/status",
            headers=cg_headers,
            json={"status": "In Progress"},
        ),
        200,
    )
    assert in_progress["status"] == "In Progress"

    completed = assert_status(
        api.patch(
            f"/api/care-requests/{req_id}/status",
            headers=cg_headers,
            json={"status": "Completed"},
        ),
        200,
    )
    assert completed["status"] == "Completed"

    # Family tracks final status; schedule respects include_completed flag
    tracked = assert_status(api.get(f"/api/care-requests/{req_id}", headers=family), 200)
    assert tracked["status"] == "Completed" and tracked["family_user_id"] == family_id

    active_schedule = assert_status(
        api.get("/api/caregivers/me/schedule", headers=cg_headers, params={"include_completed": False}),
        200,
    )
    assert active_schedule["scheduled_requests"] == []
    full_schedule = assert_status(
        api.get("/api/caregivers/me/schedule", headers=cg_headers, params={"include_completed": True}),
        200,
    )
    assert [item["request_id"] for item in full_schedule["scheduled_requests"]] == [req_id]

    # DB persistence check + downstream review compatibility (BR-12)
    _, sessions = binding
    with sessions() as db:
        row = db.scalar(select(ServiceRequest).where(ServiceRequest.id == req_id))
        assert row is not None and row.status == ServiceRequestStatus.COMPLETED

    assert_status(
        api.post(
            "/api/reviews",
            headers=family,
            json={"service_request_id": req_id, "rating": 5, "comment": "خدمات بسیار منظم و عالی بود."},
        ),
        201,
    )


def test_rejection_cancellation_and_slot_release(api):
    _, family = register_and_login(api, "cancel_family", UserRole.FAMILY)
    _, manager = register_and_login(api, "cancel_manager", UserRole.CENTER_MANAGER)

    cg = register_caregiver(
        api,
        manager,
        username="cancel_carer",
        full_name="امیر حسنی",
        skills="مراقبت سالمند",
        experience_years=4,
        approx_zone="شهرک غرب",
        available_slots="Sunday 09:00-13:00, Tuesday 14:00-18:00",
    )
    cg_headers = login_headers(api, "cancel_carer")
    recipient = create_profile(api, family)

    # 1. Caregiver rejects a Submitted request with reason -> status=Rejected, slot stays free
    req1 = assert_status(
        api.post(
            "/api/care-requests",
            headers=family,
            json={
                "recipient_id": recipient["id"],
                "caregiver_user_id": cg["user_id"],
                "scheduled_slot": "Sunday 09:00-13:00",
            },
        ),
        201,
    )
    rejected = assert_status(
        api.put(
            f"/api/care-requests/{req1['id']}/reject",
            headers=cg_headers,
            json={"reason": "در این تاریخ مرخصی ثبت شده است."},
        ),
        200,
    )
    assert rejected["status"] == "Rejected"
    assert rejected["status_reason"] == "در این تاریخ مرخصی ثبت شده است."

    # Rejecting without body also works on a fresh request
    req1b = assert_status(
        api.post(
            "/api/care-requests",
            headers=family,
            json={
                "recipient_id": recipient["id"],
                "caregiver_user_id": cg["user_id"],
                "scheduled_slot": "Sunday 09:00-13:00",
            },
        ),
        201,
    )
    rejected_no_body = assert_status(api.put(f"/api/care-requests/{req1b['id']}/reject", headers=cg_headers), 200)
    assert rejected_no_body["status"] == "Rejected" and rejected_no_body["status_reason"] is None

    # 2. Family submits, caregiver accepts (locking slot), family cancels -> slot released!
    req2 = assert_status(
        api.post(
            "/api/care-requests",
            headers=family,
            json={
                "recipient_id": recipient["id"],
                "caregiver_user_id": cg["user_id"],
                "scheduled_slot": "Sunday 09:00-13:00",
                "starts_at": "2026-12-06T09:00:00+03:30",
                "ends_at": "2026-12-06T13:00:00+03:30",
            },
        ),
        201,
    )
    assert_status(api.put(f"/api/care-requests/{req2['id']}/accept", headers=cg_headers), 200)
    assert assert_status(api.get("/api/caregivers/me/schedule", headers=cg_headers), 200)["booked_slots"] == [
        "Sunday 09:00-13:00"
    ]

    cancelled = assert_status(
        api.put(
            f"/api/care-requests/{req2['id']}/cancel",
            headers=family,
            json={"reason": "تغییر برنامه خانواده"},
        ),
        200,
    )
    assert cancelled["status"] == "Cancelled"
    assert cancelled["status_reason"] == "تغییر برنامه خانواده"

    schedule_released = assert_status(api.get("/api/caregivers/me/schedule", headers=cg_headers), 200)
    assert schedule_released["booked_slots"] == []
    assert "Sunday 09:00-13:00" in schedule_released["free_slots"]

    # Same slot and timed window can now be booked again
    req3 = assert_status(
        api.post(
            "/api/care-requests",
            headers=family,
            json={
                "recipient_id": recipient["id"],
                "caregiver_user_id": cg["user_id"],
                "scheduled_slot": "Sunday 09:00-13:00",
                "starts_at": "2026-12-06T09:00:00+03:30",
                "ends_at": "2026-12-06T13:00:00+03:30",
            },
        ),
        201,
    )
    assert_status(api.put(f"/api/care-requests/{req3['id']}/accept", headers=cg_headers), 200)

    # 3. Manager views all requests and can cancel a confirmed request
    mgr_requests = assert_status(
        api.get("/api/care-requests", headers=manager, params={"caregiver_user_id": cg["user_id"]}),
        200,
    )
    assert len(mgr_requests) == 4
    mgr_cancelled = assert_status(
        api.put(f"/api/care-requests/{req3['id']}/cancel", headers=manager, json={"reason": "لغو توسط مرکز"}),
        200,
    )
    assert mgr_cancelled["status"] == "Cancelled"


def test_unauthorized_access_idor_invalid_transitions_and_concurrent_accept(api):
    family_a_id, family_a = register_and_login(api, "sec_family_a", UserRole.FAMILY)
    _, family_b = register_and_login(api, "sec_family_b", UserRole.FAMILY)
    _, manager = register_and_login(api, "sec_manager", UserRole.CENTER_MANAGER)

    cg_a = register_caregiver(
        api,
        manager,
        username="sec_carer_a",
        full_name="مراقب الف",
        skills="مراقبت سالمند",
        experience_years=4,
        approx_zone="منطقه ونک",
        available_slots="Monday 09:00-13:00, Tuesday 09:00-13:00",
    )
    cg_b = register_caregiver(
        api,
        manager,
        username="sec_carer_b",
        full_name="مراقب ب",
        skills="مراقبت سالمند",
        experience_years=3,
        approx_zone="منطقه ونک",
        available_slots="Monday 09:00-13:00",
    )
    cg_a_headers = login_headers(api, "sec_carer_a")
    cg_b_headers = login_headers(api, "sec_carer_b")

    recipient_a = create_profile(api, family_a, full_name="سالمند الف")

    # Family B cannot submit a request for Family A's recipient
    assert_status(
        api.post(
            "/api/care-requests",
            headers=family_b,
            json={
                "recipient_id": recipient_a["id"],
                "caregiver_user_id": cg_a["user_id"],
                "scheduled_slot": "Monday 09:00-13:00",
            },
        ),
        403,
    )

    # Family A submits request to Caregiver A
    req = assert_status(
        api.post(
            "/api/care-requests",
            headers=family_a,
            json={
                "recipient_id": recipient_a["id"],
                "caregiver_user_id": cg_a["user_id"],
                "scheduled_slot": "Monday 09:00-13:00",
            },
        ),
        201,
    )
    req_id = req["id"]

    # Horizontal IDOR & RBAC checks
    assert_status(api.get(f"/api/care-requests/{req_id}"), 401)
    assert_status(api.get(f"/api/care-requests/{req_id}", headers=family_b), 403)
    assert_status(api.get(f"/api/care-requests/{req_id}", headers=cg_b_headers), 403)
    assert assert_status(api.get("/api/care-requests", headers=family_b), 200) == []
    assert assert_status(api.get("/api/care-requests", headers=cg_b_headers), 200) == []
    assert_status(
        api.get("/api/care-requests", headers=family_b, params={"recipient_id": recipient_a["id"]}),
        403,
    )
    assert_status(
        api.get("/api/care-requests", headers=family_b, params={"family_user_id": family_a_id}),
        403,
    )
    assert_status(
        api.get("/api/care-requests", headers=cg_b_headers, params={"caregiver_user_id": cg_a["user_id"]}),
        403,
    )

    # Unauthorized mutations blocked
    for headers in (family_a, family_b, cg_b_headers, manager):
        assert_status(api.put(f"/api/care-requests/{req_id}/accept", headers=headers), 403)
        assert_status(api.put(f"/api/care-requests/{req_id}/reject", headers=headers), 403)
        assert_status(
            api.patch(f"/api/care-requests/{req_id}/status", headers=headers, json={"status": "In Progress"}),
            403,
        )
    assert_status(api.put(f"/api/care-requests/{req_id}/cancel", headers=family_b), 403)
    assert_status(api.put(f"/api/care-requests/{req_id}/cancel", headers=cg_b_headers), 403)

    # Invalid state transitions from Submitted (BR-08)
    assert_status(
        api.patch(f"/api/care-requests/{req_id}/status", headers=cg_a_headers, json={"status": "In Progress"}),
        400,
    )
    assert_status(
        api.patch(f"/api/care-requests/{req_id}/status", headers=cg_a_headers, json={"status": "Completed"}),
        400,
    )
    assert_status(
        api.patch(f"/api/care-requests/{req_id}/status", headers=cg_a_headers, json={"status": "Cancelled"}),
        400,
    )
    assert_status(api.put(f"/api/care-requests/{req_id}/cancel", headers=cg_a_headers), 400)

    # Accept -> Confirmed, then test invalid transitions from Confirmed
    assert_status(api.put(f"/api/care-requests/{req_id}/accept", headers=cg_a_headers), 200)
    assert_status(api.put(f"/api/care-requests/{req_id}/accept", headers=cg_a_headers), 400)
    assert_status(api.put(f"/api/care-requests/{req_id}/reject", headers=cg_a_headers), 400)
    assert_status(
        api.patch(f"/api/care-requests/{req_id}/status", headers=cg_a_headers, json={"status": "Completed"}),
        400,
    )
    assert_status(
        api.patch(f"/api/care-requests/{req_id}/status", headers=cg_a_headers, json={"status": "Submitted"}),
        400,
    )

    # Confirmed -> In Progress, then test invalid transitions from In Progress
    assert_status(
        api.patch(f"/api/care-requests/{req_id}/status", headers=cg_a_headers, json={"status": "In Progress"}),
        200,
    )
    assert_status(api.put(f"/api/care-requests/{req_id}/cancel", headers=family_a), 400)
    assert_status(
        api.patch(f"/api/care-requests/{req_id}/status", headers=cg_a_headers, json={"status": "Confirmed"}),
        400,
    )
    assert_status(
        api.patch(f"/api/care-requests/{req_id}/status", headers=cg_a_headers, json={"status": "Rejected"}),
        400,
    )

    # In Progress -> Completed (terminal state)
    assert_status(
        api.patch(f"/api/care-requests/{req_id}/status", headers=cg_a_headers, json={"status": "Completed"}),
        200,
    )
    for status_value in ("Submitted", "Confirmed", "In Progress", "Cancelled", "Rejected"):
        assert_status(
            api.patch(
                f"/api/care-requests/{req_id}/status",
                headers=cg_a_headers,
                json={"status": status_value},
            ),
            400,
        )
    assert_status(api.put(f"/api/care-requests/{req_id}/cancel", headers=manager), 400)

    # Concurrent accepts on same caregiver and same slot -> exactly one 200, one 409
    r1 = assert_status(
        api.post(
            "/api/care-requests",
            headers=family_a,
            json={
                "recipient_id": recipient_a["id"],
                "caregiver_user_id": cg_a["user_id"],
                "scheduled_slot": "Tuesday 09:00-13:00",
            },
        ),
        201,
    )
    r2 = assert_status(
        api.post(
            "/api/care-requests",
            headers=family_a,
            json={
                "recipient_id": recipient_a["id"],
                "caregiver_user_id": cg_a["user_id"],
                "scheduled_slot": "Tuesday 09:00-13:00",
            },
        ),
        201,
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(
            pool.map(
                lambda rid: api.put(f"/api/care-requests/{rid}/accept", headers=cg_a_headers).status_code,
                [r1["id"], r2["id"]],
            )
        )
    assert sorted(codes) == [200, 409]


def test_kan29_migration_upgrade_downgrade_and_request_validation(binding):
    engine, _ = binding
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "kan28_profiles_tasks")
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO users (username, password_hash, role, full_name, failed_login_attempts, created_at)
                VALUES ('mig_fam', 'fixture', 'FAMILY', 'Legacy Family', 0, '2026-12-01 09:00:00'),
                       ('mig_cg', 'fixture', 'CAREGIVER', 'Legacy Carer', 0, '2026-12-01 09:00:00')
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO caregiver_profiles (user_id, skills, experience_years, approx_zone, available_slots, booked_slots)
                VALUES (2, 'Elder care', 4, 'Vanak', 'Monday morning', '')
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO care_recipients (family_user_id, full_name, age, emergency_contacts, created_at)
                VALUES (1, 'Legacy Elder', 80, '09121112233', '2026-12-01 09:00:00')
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO service_requests
                    (recipient_id, family_user_id, caregiver_user_id, scheduled_slot, status, created_at, updated_at)
                VALUES (1, 1, 2, 'Monday morning', 'SUBMITTED', '2026-12-01 09:00:00', '2026-12-01 09:00:00')
                """
            )
        )

    command.upgrade(config, "head")
    command.check(config)
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT is_active FROM caregiver_profiles WHERE user_id = 2")) == 1
        assert conn.scalar(text("SELECT status_reason FROM service_requests WHERE id = 1")) is None

    command.downgrade(config, "kan28_profiles_tasks")
    command.upgrade(config, "head")
    command.check(config)

    with TestClient(app) as client:
        _, family = register_and_login(client, "val_family", UserRole.FAMILY)
        _, manager = register_and_login(client, "val_manager", UserRole.CENTER_MANAGER)
        cg = register_caregiver(
            client,
            manager,
            username="val_carer",
            full_name="مراقب تست",
            skills="مراقبت سالمند",
            experience_years=2,
            approx_zone="ونک",
            available_slots="Thursday 09:00-12:00, Friday 09:00-12:00",
        )
        cg_headers = login_headers(client, "val_carer")
        recipient = create_profile(client, family)

        # Validation errors (422) and missing/non-caregiver targets (404)
        for bad_payload in (
            {"recipient_id": recipient["id"], "caregiver_user_id": cg["user_id"], "scheduled_slot": "   "},
            {
                "recipient_id": recipient["id"],
                "caregiver_user_id": cg["user_id"],
                "scheduled_slot": "Thursday 09:00-12:00",
                "starts_at": "2026-12-04T09:00:00+03:30",
            },
            {
                "recipient_id": recipient["id"],
                "caregiver_user_id": cg["user_id"],
                "scheduled_slot": "Thursday 09:00-12:00",
                "starts_at": "2026-12-04T12:00:00+03:30",
                "ends_at": "2026-12-04T09:00:00+03:30",
            },
            {
                "recipient_id": recipient["id"],
                "caregiver_user_id": cg["user_id"],
                "scheduled_slot": "Thursday 09:00-12:00",
                "extra_field": "disallowed",
            },
        ):
            assert_status(client.post("/api/care-requests", headers=family, json=bad_payload), 422)

        assert_status(
            client.post(
                "/api/care-requests",
                headers=family,
                json={"recipient_id": 99999, "caregiver_user_id": cg["user_id"], "scheduled_slot": "Thursday 09:00-12:00"},
            ),
            404,
        )
        assert_status(
            client.post(
                "/api/care-requests",
                headers=family,
                json={"recipient_id": recipient["id"], "caregiver_user_id": 99999, "scheduled_slot": "Thursday 09:00-12:00"},
            ),
            404,
        )

        # PATCH /status supports Submitted -> Confirmed and Submitted -> Rejected cleanly
        req_ok = assert_status(
            client.post(
                "/api/care-requests",
                headers=family,
                json={
                    "recipient_id": recipient["id"],
                    "caregiver_user_id": cg["user_id"],
                    "scheduled_slot": "Thursday 09:00-12:00",
                },
            ),
            201,
        )
        assert assert_status(
            client.patch(
                f"/api/care-requests/{req_ok['id']}/status",
                headers=cg_headers,
                json={"status": "Confirmed"},
            ),
            200,
        )["status"] == "Confirmed"

        req_rej = assert_status(
            client.post(
                "/api/care-requests",
                headers=family,
                json={
                    "recipient_id": recipient["id"],
                    "caregiver_user_id": cg["user_id"],
                    "scheduled_slot": "Friday 09:00-12:00",
                },
            ),
            201,
        )
        rej_res = assert_status(
            client.patch(
                f"/api/care-requests/{req_rej['id']}/status",
                headers=cg_headers,
                json={"status": "Rejected", "reason": "مشغولیت قبلی"},
            ),
            200,
        )
        assert rej_res["status"] == "Rejected" and rej_res["status_reason"] == "مشغولیت قبلی"

