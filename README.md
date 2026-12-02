# Elder-AI-System

Smart Home Care and Elderly Care Management System — Software Engineering Course, Group 15.

## Project overview

A web application for families, caregivers and care center managers to coordinate home care, manage daily tasks and track service requests. AI-assisted recommendations and summaries support coordination, not medical diagnosis or treatment.

## Phase 2 scope

- Registration, login and role-based access control.
- Care recipient profiles and daily care tasks, including status tracking.
- Caregiver management and service request submission, acceptance and tracking.
- Layered architecture, database integration and a usable web interface.
- C4 architecture documentation and an interactive Figma prototype.

Advanced AI features, automated alerts and advanced reporting are planned for later phases.

## Team

| Member | Phase 2 responsibilities |
| --- | --- |
| Borna Maherani | Jira, GitHub, caregiver and service request management, integration and delivery |
| Mohammad Erfan Rabbani | C4 architecture, layered structure, authentication and access control |
| Ali Beirami | Database, care recipient profiles and daily tasks |
| Amirali Moraveji | Figma and frontend |

## Project tracking

[Jira — Phase 2](https://kaaftarsjepeto.atlassian.net/issues?jql=project%20%3D%20KAN%20AND%20labels%20%3D%20phase-2)

[Phase 2 delivery guide and demo](docs/kan-31.md)

## Development status

The layered KAN-23 application and its database migrations share the same SQLAlchemy models.

Use synthetic test data only. Do not commit passwords, API keys or real care recipients' personal information.

## Database setup

The Python backend requires Python 3.11 or later. Run the following from the repository root in PowerShell.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:JWT_SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(48))"
$env:MANAGER_REGISTRATION_CODE = python -c "import secrets; print(secrets.token_urlsafe(32))"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app
```

Open `http://127.0.0.1:8000/health/db` to verify the API can query the migrated database. By default SQLite keeps the KAN-23 path `backend/homecare.db`. To use PostgreSQL, set `DATABASE_URL` to a PostgreSQL connection URL before running the migration and starting the API. Application sessions and migrations use the same configuration. FastAPI also runs pending migrations on startup.

See the [ERD and design constraints](docs/architecture/erd.md) and the [Alembic migrations](backend/migrations/versions). The baseline supports a new database or an existing database created by the original KAN-23 application. The next revision adds task status history and booking constraints while preserving existing KAN-23 data. If an existing database contains duplicate active bookings for a caregiver and slot, reconcile them before applying the unique index. A database made with revision `0001` from the standalone database branch has a separate schema and requires a separate data import.

Run the backend tests from `backend` with `.\.venv\Scripts\python.exe -m pytest -q tests`. The tests use temporary SQLite databases.

## Frontend setup

Run these commands in a second PowerShell window from the repository root. The locked frontend dependencies were verified on Node.js 24.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open [the frontend](http://localhost:5173). To create a synthetic manager account, select the manager role in registration and enter the value of `MANAGER_REGISTRATION_CODE` in the backend shell. Configure that code only when enrolling managers and share it with authorized operators. Existing managers can sign in without the code. Without `JWT_SECRET_KEY`, each backend process generates its own key. Use a stable, private key shared by all backend processes in a deployment. See [the environment example](backend/.env.example).

Run `npm.cmd run build` for the production bundle. Serve `frontend/dist` over HTTPS with a forward to FastAPI for `/api` and an `index.html` fallback for frontend routes. For separate frontend and API origins, set `VITE_API_URL` to the API base ending in `/api` before building and set `CORS_ALLOWED_ORIGINS` to a JSON list of the corresponding frontend origins on the backend.

See the [KAN-30 integration report](docs/kan-30.md) for reproduction commands, the demo workflow, the authorization matrix, and release limits.
