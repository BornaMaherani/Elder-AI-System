# Coordinated REST API Contract

- **Base URL:** `http://localhost:8000/api` (interactive Swagger spec at `http://localhost:8000/docs`)
- **Auth Header:** `Authorization: Bearer <access_token>` on all protected endpoints
- **Error Format:** `{"detail": "<message>"}`
- **Status Codes:** `200`, `201`, `400` (business rule), `401` (unauthenticated/bad credentials), `403` (unauthorized role / IDOR), `404`, `409` (conflict), `422` (validation), `423` (15-min lockout after >5 failed logins)

| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/register` | Public | Register a `family`, `caregiver`, or `center_manager` user |
| `POST` | `/api/auth/login` | Public | Authenticate user and return JWT + role + user profile |
| `GET` | `/api/auth/me` | All Roles | Return current authenticated user from JWT |
| `POST` | `/api/profiles` | `family` | Create elderly care recipient profile (`BR-02`) |
| `GET` | `/api/profiles/{recipient_id}` | `family` (owner) | Read own elderly profile (`403` on cross-family IDOR) |
| `POST` | `/api/care-matching` | `family` | Natural-language caregiver matching with `BR-14` safety filter |
| `POST` | `/api/care-requests` | `family` | Submit service request (`Submitted`) |
| `PUT` | `/api/care-requests/{id}/accept` | `caregiver` | Accept request (`Confirmed`) & lock schedule slot (`BR-09`) |
| `PATCH` | `/api/care-requests/{id}/status` | `caregiver` | Update request status (`In Progress`, `Completed`, `Cancelled`) |
| `POST` | `/api/tasks` | `family`, `caregiver` (meds) | Create daily task or medication reminder (`BR-03`) |
| `PATCH` | `/api/tasks/{id}/status` | `caregiver`, `family` | Update task status with accountability timestamp (`DR-02`) |
| `POST` | `/api/daily-reports` | `caregiver` | Submit caregiver daily report (`DR-01`) |
| `GET` | `/api/daily-reports/summary/{recipient_id}` | `family` (owner) | Get AI summary + raw chronological reports (`NFR-REL-02`) |
| `POST` | `/api/reviews` | `family` (owner) | Submit 1–5 rating & comment after `Completed` status (`BR-12`) |
| `POST` | `/api/center/caregivers` | `center_manager` | Register/update caregiver skills, approx zone & slots (`DR-03`) |
| `GET` | `/api/center/analytics-report` | `center_manager` | View KPI counts, avg satisfaction & AI review summary |

`POST /api/care-requests` accepts optional `starts_at` and `ends_at` as a pair of ISO 8601 datetimes with offsets. `scheduled_slot` remains the required display label. Requests that only provide the label are still accepted. Accepting a request with an already booked label or an overlapping timed window returns `409`.

The [KAN-28 integration guide](kan-28.md) describes profile, contact, task, and categorized report endpoints, with payloads and object-level permissions.
