# Coordinated REST API Contract

- **Base URL:** `http://localhost:8000/api` (interactive Swagger spec at `http://localhost:8000/docs`)
- **Auth Header:** `Authorization: Bearer <access_token>` on all protected endpoints
- **Error Format:** `{"detail": "<message>"}`. Request validation errors return a list of entries with `loc`, `msg` and `type`. Submitted values are omitted from the response.
- **Status Codes:** `200`, `201`, `400` (business rule), `401` (unauthenticated/bad credentials), `403` (unauthorized role / IDOR), `404`, `409` (conflict), `422` (validation), `423` (15-min lockout after >5 failed logins)

| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/register` | Public with manager enrollment check | Register a `family` or `caregiver`. The `center_manager` role requires `manager_registration_code` matching the backend's configured code. |
| `POST` | `/api/auth/login` | Public | Authenticate user and return JWT + role + user profile |
| `GET` | `/api/auth/me` | All Roles | Return current authenticated user from JWT |
| `POST` | `/api/profiles` | `family` | Create elderly care recipient profile (`BR-02`) |
| `GET` | `/api/profiles/{recipient_id}` | `family` (owner) | Read own elderly profile (`403` on cross-family IDOR) |
| `POST` | `/api/care-matching` | `family` | Natural-language caregiver matching with `BR-14` safety filter |
| `GET` | `/api/caregivers` | `family`, `center_manager` | Non-AI database search & filtering of caregivers (`skill`, `approx_zone`, `min_experience`, `slot`, `starts_at`/`ends_at`) |
| `GET` | `/api/caregivers/{caregiver_user_id}` | `family`, `center_manager`, `caregiver` (self) | Read caregiver profile & availability details (`DR-03` approx zone, no private phone for family) |
| `GET` | `/api/caregivers/me` | `caregiver` | Read authenticated caregiver's own profile & slots |
| `PUT` | `/api/caregivers/me/availability` | `caregiver` | Update authenticated caregiver's available slots (`FR-CRG-03`) |
| `GET` | `/api/caregivers/me/schedule` | `caregiver` | View accepted services in caregiver's work schedule (`FR-CRG-02`) |
| `POST` | `/api/care-requests` | `family` | Submit service request (`Submitted`) |
| `GET` | `/api/care-requests` | `family`, `caregiver`, `center_manager` | List role-scoped service requests (`status`, `recipient_id`, `caregiver_user_id`, `family_user_id`) |
| `GET` | `/api/care-requests/{id}` | `family` (owner), `caregiver` (assigned), `center_manager` | Track single service request details & status (`FR-FAM-08`) |
| `PUT` | `/api/care-requests/{id}/accept` | `caregiver` (assigned) | Accept request (`Confirmed`) & lock schedule slot (`BR-09`) |
| `PUT` | `/api/care-requests/{id}/reject` | `caregiver` (assigned) | Reject `Submitted` request (`Rejected`) with optional reason (`FR-CRG-01`) |
| `PUT` | `/api/care-requests/{id}/cancel` | `family` (owner), `caregiver` (assigned), `center_manager` | Cancel eligible request (`Cancelled`) & release locked slot if previously confirmed |
| `PATCH` | `/api/care-requests/{id}/status` | `caregiver` (assigned) | Validated status transition (`BR-08`: `Confirmed`, `Rejected`, `In Progress`, `Completed`, `Cancelled`) |
| `POST` | `/api/tasks` | `family`, `caregiver` (meds) | Create daily task or medication reminder (`BR-03`) |
| `PATCH` | `/api/tasks/{id}/status` | `caregiver`, `family` | Update task status with accountability timestamp (`DR-02`) |
| `POST` | `/api/daily-reports` | `caregiver` | Submit caregiver daily report (`DR-01`) |
| `GET` | `/api/daily-reports/summary/{recipient_id}` | `family` (owner) | Get AI summary + raw chronological reports (`NFR-REL-02`) |
| `POST` | `/api/reviews` | `family` (owner) | Submit 1–5 rating & comment after `Completed` status (`BR-12`) |
| `POST` | `/api/center/caregivers` | `center_manager` | Upsert caregiver profile for existing `caregiver` user (`DR-03`) |
| `POST` | `/api/center/caregivers/register` | `center_manager` | Atomically register new `caregiver` account + profile reusing JWT/Bcrypt auth |
| `GET` | `/api/center/caregivers` | `center_manager` | List & filter all center caregivers (including inactive) |
| `GET` | `/api/center/caregivers/{caregiver_user_id}` | `center_manager` | View full caregiver details including account contact info |
| `PATCH` | `/api/center/caregivers/{caregiver_user_id}` | `center_manager` | Update caregiver user & profile info (`FR-MGR-01`) |
| `PUT` | `/api/center/caregivers/{caregiver_user_id}/availability` | `center_manager` | Manage caregiver available slots & active status |
| `GET` | `/api/center/caregivers/{caregiver_user_id}/schedule` | `center_manager` | Monitor caregiver work schedule (`FR-MGR-02`) |
| `GET` | `/api/center/analytics-report` | `center_manager` | View KPI counts, avg satisfaction & AI review summary |

`POST /api/care-requests` accepts optional `starts_at` and `ends_at` as a pair of ISO 8601 datetimes with offsets. `scheduled_slot` remains the required display label. Requests that only provide the label are still accepted. Accepting a request with an already booked label or an overlapping timed window returns `409`.

Registration passwords must fit bcrypt's 72-byte UTF-8 limit, including in the atomic caregiver registration endpoint. `POST /api/daily-reports` applies the same assignment check as caregiver access to the care profile.

The [KAN-28 integration guide](kan-28.md) describes profile, contact, task, and categorized report endpoints, with payloads and object-level permissions.
The [KAN-29 integration guide](kan-29.md) describes caregiver management, non-AI caregiver search, service request lifecycle, work schedule endpoints, status transitions, and role-based permissions.
