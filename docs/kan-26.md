# KAN-26 frontend handoff

The Persian RTL React application uses the merged KAN-24, KAN-28 and KAN-29 FastAPI services. The Phase 2 requirements govern the scope, the server governs permissions and data rules, and the KAN-25 handoffs govern the visual and interaction reference.

## Run locally

The backend uses Python 3.11+ and the frontend uses a Node.js release supported by the locked Vite version (verified on Node 24). Start each service in its own PowerShell window.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DATABASE_URL = 'sqlite:///./kan26-demo.db'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
cd frontend
npm ci
npm run dev
```

Open [the frontend](http://localhost:5173) and check [database health](http://127.0.0.1:8000/health/db). FastAPI runs the Alembic migrations during startup. The Vite dev server proxies `/api` to the backend. Set `ELDER_API_PROXY` before starting Vite to use a different local origin. A deployed build expects the UI and `/api` on the same origin, with unknown frontend paths served from `index.html`. Set `VITE_API_URL` at build time for an explicitly configured cross-origin API and configure the allowed origin on the API.

For a demo, create a manager and a family account via registration with synthetic details. Use the [current setup instructions](../README.md#frontend-setup) to configure manager enrollment. Sign in as manager and register a caregiver account and profile with skills, zone and named availability. From the family account create a care profile, find the caregiver and request a named slot. Sign in as that caregiver in a separate browser profile and accept it. The family can now assign a task to that caregiver. Create a test task with an elapsed Tehran time to exercise status updates. Use the same request to demonstrate start, completion and the manager calendar.

## Routes, Figma and REST calls

Authenticated paths below are relative to `/dashboard/family`, `/dashboard/caregiver` or `/dashboard/center_manager`. Backend paths are relative to `/api`. Figma screen names match the KAN-25 handoff. Outcomes and overlays share their workflow routes.

| Role | Route or state | Figma | Backend calls | SRS / use cases |
| --- | --- | --- | --- | --- |
| Public | `/`, `/login` and invalid or locked credentials | AUTH-01–04 | `POST /auth/login` | FR-AUTH-02/03, UC-01 |
| Public | `/register` | AUTH-05 | `POST /auth/register` | FR-AUTH-01, UC-01 |
| Shared | Forbidden route, `/account`, logout dialog | AUTH-06/07, OVL-Logout, MGR-10 | `GET /auth/me` for restored sessions, 403 on forbidden API access, logout clears the client bearer token | FR-AUTH-03, FR-AUTH-04 (account view/logout), NFR-SEC-02 |
| Family | Home | FAM-01, TAB-01, DSK-01 | `GET /profiles`, `GET /profiles/{id}/tasks/summary?date=`, `GET /care-requests` | FR-FAM-01/08, FR-TASK-04 |
| Family | `/profiles`, `/profiles/new`, `/profiles/:id`, `/profiles/:id/edit` | FAM-02–07 | `GET/POST /profiles`, `GET/PATCH /profiles/{id}`, contact `POST/PATCH/DELETE`; contacts are returned by profile detail | FR-FAM-01–03, BR-02, UC-02 |
| Family | `/tasks`, `/tasks/new`, `/tasks/:id`, `/tasks/:id/edit` | FAM-08–10 | `GET /profiles/{id}/tasks/summary`, `POST /tasks`, `GET/PATCH /tasks/{id}`, `PATCH /tasks/{id}/status`, active assignments from `GET /care-requests` | FR-FAM-04, FR-TASK-01–04, BR-03–06, DR-02/04, UC-03/07 |
| Family | `/services`, `/services/:id`, `/services/:id/request` | FAM-11–15 | `GET /caregivers`, `GET /caregivers/{id}`, `GET /profiles`, `POST /care-requests` | FR-FAM-07, DR-03, UC-05 |
| Family | `/requests`, `/requests/:id` | FAM-16–18, OVL-CancelReq | `GET /care-requests`, `GET /care-requests/{id}`, `PUT /care-requests/{id}/cancel` | FR-FAM-08, BR-08, UC-05 |
| Caregiver | Home | CRG-01, TAB-02 | `GET /care-requests?status=Submitted`, `GET /caregivers/me/schedule`, `GET /tasks/assigned?date=` | FR-CRG-01–04 |
| Caregiver | `/tasks`, `/tasks/new`, `/tasks/:id`, `/tasks/:id/edit` | CRG-02–05 | `GET /tasks/assigned`, `GET /tasks/{id}`, `GET /profiles/{id}/care`, `PATCH /tasks/{id}/status`, `POST /tasks`, `PATCH /tasks/{id}` for medication | FR-CRG-04, FR-TASK-03, BR-03/05, DR-02/04, UC-07 |
| Caregiver | `/requests`, `/requests/:id`, `/schedule` | CRG-06–11, OVL-RejectReq | Request list/detail, `PUT /care-requests/{id}/accept`, `/reject`, `/cancel`, `PATCH /care-requests/{id}/status`, `GET /caregivers/me/schedule` | FR-CRG-01–03, BR-08/09, UC-06, AC-03 |
| Caregiver | `/availability` | CRG-12 | `GET /caregivers/me`, `PUT /caregivers/me/availability` | FR-CRG-03 |
| Manager | Home | MGR-01, TAB-03, DSK-02 | `GET /center/caregivers`, `GET /care-requests` for operational counts | FR-MGR-01/02 |
| Manager | `/caregivers`, `/caregivers/new`, `/caregivers/:id`, `/caregivers/:id/edit`, `/caregivers/:id/availability` | MGR-02–06 | `GET /center/caregivers`, `POST /center/caregivers/register`, `GET/PATCH /center/caregivers/{id}`, `PUT /center/caregivers/{id}/availability` | FR-MGR-01, DR-03, UC-10 |
| Manager | `/requests`, `/requests/:id`, `/schedules`, `/schedules/:id` | MGR-07–09 | Request list/detail/cancel, caregiver directory, `GET /center/caregivers/{id}/schedule` | FR-MGR-02, BR-08, UC-10 |

## Design and interaction

- The self-hosted Vazirmatn variable font, CSS tokens and semantic colors follow the teal, white and peach handoff. Persian digits and Solar Hijri dates use the browser's Persian calendar. Date inputs accept Persian or Latin digits and are converted at submission to Gregorian dates or timezone-aware ISO timestamps in Tehran.
- Mobile uses a fixed bottom tab bar, tablet an 84 px right rail, and desktop a 240 px right sidebar. The workspace uses logical CSS properties and a two-column grid at tablet and desktop widths. The dashboard shows live counts from the role's data.
- Browser navigation, pressed controls, selected filters, and status changes use 130–260 ms transitions. Sheets enter from the bottom in 300 ms, use the native dialog focus trap, and close via the close control, Escape or backdrop. Logout is centered. Reduced-motion suppresses movement and shimmer. Success states use status announcements and update persistent detail views. Authentication outcomes and action confirmation use the shared UI.
- The latest handoff supplied rendered captures of the welcome and three role dashboards. Live Figma inspection hit the Starter quota, including direct frame export. The captures and documented tokens guided this implementation. The welcome mark and interface icons use Lucide primitives. Individual asset and frame parity, full WCAG conformance, and screen reader behavior remain unverified.

## Scope and compatibility

- The registration endpoint accepts all three roles. KAN-30 added a server-configured enrollment code for managers. The manager's atomic caregiver registration creates a caregiver account with its care profile. A caregiver who self-registers can authenticate and will see an explanation until a manager provisions a profile.
- The backend stores an editable named availability list separately from bookings. The UI shows booked slots and retains currently booked labels when saving availability. The API controls overlap, transitions and authorization. A completed booking remains in the schedule as defined by KAN-29.
- Manager visibility follows the server's manager role scope. The service has no per-center tenancy assignment layer. The family dashboard starts on the first owned care profile and offers a profile selector for households with more than one profile.
- Account editing and password recovery require backend support. AI matching and summaries, automated notifications, ratings, advanced reporting and payment remain outside this frontend's scope. A prototype role switch is omitted from production navigation.
- Integration changed the frontend only. See [the API contract](api-contract.md), [KAN-28](kan-28.md), and [KAN-29](kan-29.md) for backend constraints and endpoint details.

## Files

- Entry point, RTL styles and workspace: `frontend/index.html`, `frontend/src/App.tsx`, `frontend/src/index.css`, `frontend/src/App.css`, `frontend/src/components/Workspace.tsx`, `frontend/src/components/ui.tsx`, and `frontend/src/components/ProtectedRoute.tsx`.
- API, authentication and locale: `frontend/src/services/apiClient.ts`, `frontend/src/context/AuthContext.tsx`, `frontend/src/types/api.ts`, and `frontend/src/utils/locale.ts`.
- Feature screens: `frontend/src/pages/LoginPage.tsx`, `RoleDashboards.tsx`, `ProfilesPage.tsx`, `TasksPage.tsx`, `RequestsPage.tsx`, and `CaregiversPage.tsx`.
- Setup and tests: `frontend/package.json`, `frontend/package-lock.json`, `frontend/vite.config.ts`, `frontend/playwright.config.ts`, `frontend/e2e/phase2.spec.ts`, `frontend/.gitignore`, and `frontend/README.md`.

## Verify with a fresh test database

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q tests
cd ..\frontend
npm run build
npm run lint
$env:ELDER_TEST_PYTHON = (Resolve-Path '..\backend\.venv\Scripts\python.exe').Path
npm run test:e2e -- --reporter=list
```

Playwright requires Chrome (or set `PLAYWRIGHT_CHROME_CHANNEL=msedge` when Edge is installed). It starts its own local FastAPI and Vite servers, creates a uniquely named SQLite database and uses synthetic data. Optional overrides include `ELDER_TEST_API_PORT` and `ELDER_TEST_WEB_PORT`. Set `KAN26_SCREENSHOTS` to an output directory to write representative images while the tests run.

| Check | Result |
| --- | --- |
| `python -m pytest -q tests` | 15 passed. Starlette emitted a test-client dependency deprecation warning. |
| `npm run build` | Passed. The initial app bundle is approximately 104 kB gzip. |
| `npm run lint` | Exit code 0 with seven Fast Refresh warnings for modules that co-locate hooks or helpers with components. |
| `npm run test:e2e -- --reporter=list` | 2 passed against live FastAPI, SQLite and Chrome. |

The browser suite verified synthetic registration, invalid and locked login, protected routes, session restore and expiry, logout, profile creation/editing and ownership, contacts, duplicate submission prevention, assigned tasks and status persistence, the caregiver medication reminder, filtered caregiver search with Solar Hijri dates, booking, approval, rejection, cancellation, conflict handling and availability, manager registration and schedule monitoring, server and network error feedback, Escape dismissal, focus restoration, and reduced motion. The family dashboard had no horizontal page overflow at 360, 390, 430, 768, 1280 and 1920 px. Visual review used captures of both authentication screens and the role workflows across mobile, tablet and desktop.

## KAN-30 handoff

Review the remaining Figma frames when design exports are accessible, and verify keyboard and screen-reader flows across browsers. Repeat the browser suite against the deployment profile and the team's PostgreSQL environment. The test data is synthetic and the test suite uses a dedicated SQLite database.

## متن پیشنهادی برای Jira

رابط فارسی و راست‌به‌چپ فاز دوم برای خانواده، مراقب و مسئول مرکز به API واقعی متصل شد. ثبت‌نام و ورود، ایجاد و ویرایش پروندهٔ سالمند، ثبت و پیگیری وظایف، جست‌وجوی مراقب، چرخهٔ درخواست خدمت و مدیریت مراقبان در مرورگر بررسی شدند. راهنمای اجرا، نگاشت صفحه‌ها به API و سناریوهای تست در مستند KAN-26 ثبت شده‌اند. بازبینی کامل همهٔ صفحه‌ها و دارایی‌های بصری فیگما به دلیل سقف طرح Starter برای آزمون یکپارچگی باقی است.
