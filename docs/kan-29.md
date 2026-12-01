# KAN-29 Caregiver & Service Request Management

The backend covers `PBI-05` and `PBI-07` (`FR-MGR-01`, `FR-MGR-02`, `FR-FAM-07`, `FR-FAM-08`, `FR-CRG-01`, `FR-CRG-02`, `FR-CRG-03`, `BR-08`, `BR-09`, `DR-03`, and non-AI caregiver selection consistent with `NFR-REL-02`). It reuses the existing FastAPI layered architecture, KAN-24 JWT/Bcrypt authentication (`users` table and `UserRole.CAREGIVER`), KAN-27 database constraints, and KAN-28 care recipient ownership.

## API contract for frontend integration

Base path is `/api`. Send `Authorization: Bearer <token>` on every endpoint. Domain errors use `{"detail": "<message>"}`. FastAPI schema validation errors return `422`. Caregivers are consistently identified across all endpoints by `caregiver_user_id` (`users.id`).

### A. Care Center Manager — Caregiver Management

| Method and path | Role | Purpose | Success | Relevant errors |
| --- | --- | --- | --- | --- |
| `POST /center/caregivers/register` | `center_manager` | Register a new `caregiver` account + profile atomically (reuses Bcrypt cost=12 & `/api/auth/login`) | `201` `CaregiverManagerResponse` | `401`, `403`, `409` duplicate username, `422` |
| `POST /center/caregivers` | `center_manager` | Create/update profile for an existing `caregiver` user (`user_id`) | `201` `CaregiverManagerResponse` | `400` wrong user role, `401`, `403`, `404` unknown user, `422` |
| `GET /center/caregivers` | `center_manager` | List & filter center caregivers (`q`, `skill`, `approx_zone`, `min_experience`, `slot`, `starts_at`, `ends_at`, `is_active`, `available_only`) | `200` `[CaregiverManagerResponse]` | `401`, `403`, `422` |
| `GET /center/caregivers/{caregiver_user_id}` | `center_manager` | View full caregiver details including `username` and `phone` | `200` `CaregiverManagerResponse` | `401`, `403`, `404` |
| `PATCH /center/caregivers/{caregiver_user_id}` | `center_manager` | Partially update caregiver user info (`full_name`, `phone`) and profile (`skills`, `experience_years`, `approx_zone`, `available_slots`, `is_active`) | `200` `CaregiverManagerResponse` | `401`, `403`, `404`, `422` |
| `PUT /center/caregivers/{caregiver_user_id}/availability` | `center_manager` | Manage caregiver `available_slots` and optional `is_active` flag | `200` `CaregiverManagerResponse` | `401`, `403`, `404`, `422` |
| `GET /center/caregivers/{caregiver_user_id}/schedule` | `center_manager` | Monitor caregiver work schedule (`include_completed`, `status`) | `200` `CaregiverScheduleResponse` | `401`, `403`, `404`, `422` |

### B. Caregiver Search, Details & Self-Schedule

| Method and path | Role | Purpose | Success | Relevant errors |
| --- | --- | --- | --- | --- |
| `GET /caregivers` | `family`, `center_manager` | Ordinary non-AI database search/filter (`q`, `skill`, `approx_zone`, `min_experience`, `slot`, `starts_at`, `ends_at`, `available_only=true`) | `200` `[CaregiverProfileResponse]` (omits `phone` & `username`) | `401`, `403`, `422` |
| `GET /caregivers/{caregiver_user_id}` | `family`, `center_manager`, `caregiver` (self) | View caregiver profile & free slots before requesting service | `200` `CaregiverProfileResponse` | `401`, `403`, `404` |
| `GET /caregivers/me` | `caregiver` | View authenticated caregiver's own profile | `200` `CaregiverManagerResponse` | `401`, `403`, `404` |
| `PUT /caregivers/me/availability` | `caregiver` | Update authenticated caregiver's own `available_slots` | `200` `CaregiverManagerResponse` | `401`, `403`, `404`, `422` |
| `GET /caregivers/me/schedule` | `caregiver` | View accepted/active/completed services in work schedule (`include_completed=true`, `status`) | `200` `CaregiverScheduleResponse` | `401`, `403`, `404`, `422` |

### C. Service Request Lifecycle & Tracking

| Method and path | Role | Purpose | Success | Relevant errors |
| --- | --- | --- | --- | --- |
| `POST /care-requests` | `family` (recipient owner) | Submit new service request (`Submitted`) | `201` `ServiceRequestResponse` | `400` inactive caregiver, `403` non-owned recipient, `404`, `409` slot/window booked, `422` |
| `GET /care-requests` | `family`, `caregiver`, `center_manager` | List role-scoped requests (`status`, `recipient_id`, `caregiver_user_id`, `family_user_id`) | `200` `[ServiceRequestResponse]` | `401`, `403` cross-user filter, `404` |
| `GET /care-requests/{request_id}` | `family` (owner), `caregiver` (assigned), `center_manager` | Track status and details of a single request | `200` `ServiceRequestResponse` | `401`, `403` IDOR, `404` |
| `PUT /care-requests/{request_id}/accept` | `caregiver` (assigned) | Accept `Submitted` request -> `Confirmed` & lock work schedule (`BR-09`) | `200` `ServiceRequestResponse` | `400` invalid state, `403`, `404`, `409` slot/window conflict |
| `PUT /care-requests/{request_id}/reject` | `caregiver` (assigned) | Reject `Submitted` request -> `Rejected` with optional `{"reason": "..."}` | `200` `ServiceRequestResponse` | `400` invalid state, `403`, `404`, `422` |
| `PUT /care-requests/{request_id}/cancel` | `family` (owner), `caregiver` (assigned), `center_manager` | Cancel eligible request -> `Cancelled` (frees locked slot if previously `Confirmed`/`In Progress`) | `200` `ServiceRequestResponse` | `400` invalid state for role, `403`, `404`, `422` |
| `PATCH /care-requests/{request_id}/status` | `caregiver` (assigned) | Validated caregiver status update (`BR-08`) with optional `reason` | `200` `ServiceRequestResponse` | `400` invalid transition, `403`, `404`, `409` conflict, `422` |

## Service request state machine (`BR-08`, `BR-09`, `UC-06`, `AD-01`)

- `Submitted` -> `Confirmed` (assigned `caregiver`: locks slot/window in schedule; `409` on conflict)
- `Submitted` -> `Rejected` (assigned `caregiver`: terminal; slot remains free)
- `Submitted` -> `Cancelled` (owning `family` or `center_manager`: terminal)
- `Confirmed` -> `In Progress` (assigned `caregiver`)
- `Confirmed` -> `Cancelled` (owning `family`, assigned `caregiver`, or `center_manager`: terminal; releases locked slot/window)
- `In Progress` -> `Completed` (assigned `caregiver`: terminal; keeps booking history and enables `BR-12` review)
- `In Progress` -> `Cancelled` (assigned `caregiver` or `center_manager`: terminal; releases locked slot/window)
- Terminal states (`Completed`, `Rejected`, `Cancelled`) reject all further transitions with `400`.

## Example payloads

**Register caregiver account + profile (`POST /api/center/caregivers/register`)**

```json
{
  "username": "neda_carer",
  "password": "CaregiverPass123!",
  "full_name": "ندا رضایی",
  "phone": "09124445566",
  "skills": ["مراقبت سالمند", "یادآوری دارو"],
  "experience_years": 6,
  "approx_zone": "منطقه ونک",
  "available_slots": ["Wednesday 14:00-18:00", "Friday 09:00-13:00"],
  "is_active": true
}
```

Both comma-separated strings (English `,` or Persian `،`) and JSON string arrays are accepted for `skills` and `available_slots`. Responses provide both legacy string fields (`skills`, `available_slots`, `booked_slots`) and parsed arrays (`skill_list`, `available_slot_list`, `booked_slot_list`, `free_slot_list`).

**Submit service request (`POST /api/care-requests`)**

```json
{
  "recipient_id": 1,
  "caregiver_user_id": 4,
  "scheduled_slot": "Wednesday 14:00-18:00",
  "starts_at": "2026-12-03T14:00:00+03:30",
  "ends_at": "2026-12-03T18:00:00+03:30",
  "notes": "نیاز به همراهی و یادآوری داروی عصر"
}
```

`starts_at` and `ends_at` are optional ISO 8601 datetimes with timezone offsets (must be provided as a pair with `ends_at > starts_at` and are stored in UTC).

## Database changes

Revision `kan29_caregivers_requests` extends `kan28_profiles_tasks`:
- Adds PostgreSQL enum value `'REJECTED'` to `servicerequeststatus` (SQLite stores the status in `VARCHAR(11)` without recreating the table).
- Adds `caregiver_profiles.is_active` (`BOOLEAN NOT NULL DEFAULT true`).
- Adds `service_requests.status_reason` (`TEXT NULL`).
- Adds query indexes `ix_service_requests_family_status`, `ix_service_requests_caregiver_status`, and `ix_service_requests_recipient`.

## Requirement traceability

| ID | Behavior | Implementation | Verification | Status |
| --- | --- | --- | --- | --- |
| `FR-MGR-01`, `UC-10`, `PBI-05`, `DR-03` | Manager caregiver registration, listing, detail, update, availability & approx zone | `center.py`, `CareCoordinationService`, `CareRepository` | `test_center_manager_caregiver_management_and_auth_reuse` | PASS |
| `FR-MGR-02`, `UC-10` | Manager request inspection, cancellation & caregiver schedule monitoring | `center.py`, `caregiver.py`, `CareCoordinationService` | `test_complete_service_request_workflow_and_schedule_tracking`, `test_rejection_cancellation_and_slot_release` | PASS |
| `FR-FAM-07`, `NFR-REL-02` | Non-AI caregiver search/filtering, privacy-safe detail view, request submission | `GET /api/caregivers`, `GET /api/caregivers/{id}`, `POST /api/care-requests` | `test_family_non_ai_caregiver_search_filtering_and_privacy`, live E2E | PASS |
| `FR-FAM-08`, `UC-05`, `TC-010` | Family request list & real-time status tracking with IDOR protection | `GET /api/care-requests`, `GET /api/care-requests/{id}` | `test_complete_service_request_workflow_and_schedule_tracking`, `test_unauthorized_access_idor_invalid_transitions_and_concurrent_accept` | PASS |
| `FR-CRG-01`, `UC-06` alt `2-الف`, `AD-01` | Caregiver assigned request view, acceptance & rejection | `GET /api/care-requests`, `PUT /accept`, `PUT /reject` | `test_complete_service_request_workflow_and_schedule_tracking`, `test_rejection_cancellation_and_slot_release` | PASS |
| `FR-CRG-02`, `BR-09`, `AC-03`, `TC-009` | Automatic work schedule entry & booking conflict locking (including concurrent accepts & slot release on cancel) | `CareRepository.save_service_request`, `GET /api/caregivers/me/schedule` | `test_complete_service_request_workflow_and_schedule_tracking`, `test_rejection_cancellation_and_slot_release`, `test_unauthorized_access_idor_invalid_transitions_and_concurrent_accept` | PASS |
| `FR-CRG-03`, `BR-08`, `US-05` | Caregiver self-availability management & validated lifecycle transitions | `PUT /api/caregivers/me/availability`, `PATCH /api/care-requests/{id}/status` | `test_center_manager_caregiver_management_and_auth_reuse`, `test_unauthorized_access_idor_invalid_transitions_and_concurrent_accept` | PASS |
| `BR-01`, `NFR-SEC-02`, `R-01`, `R-02` | Server-side RBAC, horizontal IDOR isolation & no private caregiver phone leak to families | `require_roles`, scoped queries, split manager/public response schemas | All KAN-29 tests + existing KAN-24 & KAN-28 suites | PASS |
| `KAN-26` Frontend UI | Caregiver management, search, request tracking & caregiver schedule pages | Backend API ready; frontend screens owned by KAN-26 | Outside KAN-29 backend scope | PENDING (KAN-26) |
