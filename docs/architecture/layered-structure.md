# Layered Project Structure

## Agreed Technology Stack
- **Frontend (Presentation UI):** React + Vite + TypeScript + React Router
- **Backend (REST API & Business Logic):** Python + FastAPI + Pydantic v2
- **Data Access & Database:** SQLAlchemy 2.0 ORM + SQLite (local dev) / PostgreSQL (production)
- **Background Jobs:** APScheduler (1-minute overdue critical task monitor for BR-10)
- **External Integrations:** Adapter Pattern (`AIAdapter`, `NotificationAdapter`) for NFR-MNT-01 & NFR-REL-02

## Architectural Layers & Dependency Rule
Dependencies flow strictly downward: **Presentation Layer -> Business Logic Layer -> Data Access Layer**.

1. **Presentation Layer (`frontend/src/` & `backend/app/api/`, `backend/app/schemas/`):**
   - Renders role-specific views for `family`, `caregiver`, and `center_manager`.
   - Parses HTTP requests, validates JSON payloads via Pydantic DTOs, enforces JWT + RBAC (`require_roles`), and maps exceptions to HTTP status codes.
   - Never writes SQL queries or embeds domain rules.

2. **Business Logic Layer (`backend/app/services/`, `backend/app/core/security.py`):**
   - Implements SRS business rules (`BR-01`..`BR-14`) and domain constraints (`DR-01`..`DR-04`).
   - Enforces Bcrypt password hashing (cost factor >= 12), 5-attempt login lockout (15 minutes), caregiver slot locking, medical safety guardrails (`BR-14`), and graceful AI fallback (`NFR-REL-02`).

3. **Data Access Layer (`backend/app/db/`, `backend/app/models/`, `backend/app/repositories/`):**
   - Defines relational ORM tables (`User`, `CareRecipient`, `CaregiverProfile`, `ServiceRequest`, `DailyTask`, `DailyReport`, `Review`, `SecurityAuditLog`) and isolates all database transactions inside `UserRepository` and `CareRepository`.
