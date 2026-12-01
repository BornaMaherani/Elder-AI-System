# Elder-AI-System

Smart Home Care and Elderly Care Management System — Software Engineering Course, Group 15.

## Project overview

A web application for families, caregivers and care center managers to coordinate home care, manage daily tasks and track service requests. AI-assisted recommendations and summaries support coordination, not medical diagnosis or treatment.

## Phase 2 scope (planned)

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

## Development status

The FastAPI database foundation is available. The phase 2 application workflows are under development.

Use synthetic test data only. Do not commit passwords, API keys or real care recipients' personal information.

## Database setup

The Python backend requires Python 3.11 or later. Run the following from the repository root in PowerShell.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app
```

Open `http://127.0.0.1:8000/health/db` to verify the API can query the migrated database and read the initial roles. By default SQLite stores data in `backend/elder_ai.db`. To use an existing PostgreSQL database, set the `DATABASE_URL` environment variable to a PostgreSQL connection URL before running the migration and starting the API. Application sessions and migrations use the same setting.

See the [ERD and design constraints](docs/architecture/erd.md) and [initial Alembic migration](backend/migrations/versions/0001_create_initial_home_care_schema.py). The migration creates the tables and indexes, seeds the three roles, and installs the calendar overlap guard and task status view. Use migrations for schema changes.

Run the schema tests from `backend` with `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`. The tests use temporary SQLite databases.
