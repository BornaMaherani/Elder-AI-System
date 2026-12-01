# KAN-28 Elderly profiles and daily care tasks

The backend covers PBI-02, PBI-03 and PBI-04. It uses the existing FastAPI routers, shared SQLAlchemy models, repository and service layers, JWT roles, and the KAN-29 service request relationship. The branch is ready for backend integration review. The KAN-26 screens and independent Jira acceptance review remain separate team checks.

## API contract for frontend integration

Base path is `/api`. Send `Authorization: Bearer <token>` for each call. Every example below is fictional. Profile owners can manage contacts and edit tasks. A caregiver with a `Confirmed` or `In Progress` service request can read the relevant care information and manage reminders assigned to themselves. A caregiver can read their own tasks and register execution status when the task has an accepted service relationship, including a completed service for corrections. A family owner may record execution and may assign a task to themselves or to an assigned caregiver.

| Method and example path | Authorization | Example input | Successful output | Relevant errors |
| --- | --- | --- | --- | --- |
| `POST /profiles` | Family | Profile A | `201` profile | `422` missing or invalid contact, name or age |
| `GET /profiles` | Family | No body | `200 [profile]` for own profiles | `401`, `403` |
| `GET /profiles/12` | Owning family | No body | `200` profile | `403`, `404` |
| `PATCH /profiles/12` | Owning family | `{"daily_routine":"Breakfast at home"}` | `200` updated profile | `403`, `404`, `422` |
| `GET /profiles/12/care` | Currently assigned caregiver | No body | `200 {"id":12,"full_name":"Example Person","age":78,"daily_routine":"Breakfast at home","care_needs":null,"required_activities":"Walking"}` | `403`, `404` |
| `GET /profiles/12/contacts` | Owning family | No body | `200 [contact]` | `403`, `404` |
| `POST /profiles/12/contacts` | Owning family | Contact B | `201` contact | `403`, `404`, `422` |
| `PATCH /profiles/12/contacts/3` | Owning family | `{"phone":"+12025550103"}` | `200` updated contact | `403`, `404`, `422` |
| `DELETE /profiles/12/contacts/3` | Owning family | No body | `204` empty body | `403`, `404`, `409` for last valid contact |
| `POST /tasks` | Owning family or assigned caregiver creating own medication reminder | Task C | `201` task plus `scheduling_warning` | `403`, `404`, `422` |
| `GET /profiles/12/tasks?date=2026-12-01` | Owning family or currently assigned caregiver reading own tasks | Query | `200 [task]`, ordered by time and ID | `403`, `404`, `422` |
| `GET /tasks/assigned?status=Pending` | Family or caregiver | Query | `200 [task]` scoped to authenticated responsible user and their authorized records | `401`, `403`, `422` |
| `GET /tasks/8` | Owning family or authorized responsible caregiver | No body | `200` task | `403`, `404` |
| `PATCH /tasks/8` | Owning family or currently assigned caregiver editing own medication reminder | `{"instructions":"See the recorded care plan."}` | `200` task plus `scheduling_warning` | `403`, `404`, `422` |
| `PATCH /tasks/8/status` | Owning family or authorized responsible caregiver | `{"status":"Completed"}` | `200` task with new status, actor and timestamp | `403`, `404`, `409` before due time, `422` |
| `GET /profiles/12/tasks/summary?date_from=2026-12-01&date_to=2026-12-02` | Owning family | Query | `200` Report D | `403`, `404`, `422` |

Protected calls without a valid token return `401`. Domain errors have `{"detail":"message"}`. FastAPI validation errors may return `detail` as an array of field errors. The shared frontend client handles empty `204` responses.

**Profile A and Contact B**

```json
{
  "full_name": "Example Person",
  "age": 78,
  "daily_routine": "Breakfast at home",
  "care_needs": null,
  "required_activities": "Walking",
  "contacts": [
    {"full_name":"Example Contact","phone":"+1 (202) 555-0101","contact_type":"responsible"}
  ]
}
```

The profile response adds `id`, `family_user_id` and the compatibility field `emergency_contacts`. Contact B may use `{"full_name":"Example Relative","phone":"+12025550102","relationship_to_recipient":"Relative","contact_type":"emergency"}`. The response adds a contact `id`, normalizes the phone and returns the optional text fields as strings or `null`. Clients may send either `contacts` or the legacy text field `emergency_contacts`. Sending contacts on profile PATCH replaces the list atomically. Use a contact subroute to modify one record. At least one valid phone must remain. Caregiver care views omit household contact data.

**Task C**

```json
{
  "recipient_id": 12,
  "assigned_caregiver_id": 5,
  "title": "Medication reminder",
  "task_type": "medication",
  "medication_name": "Fictional medicine",
  "instructions": "See the recorded care plan.",
  "due_time": "2026-12-01T10:00:00+03:30",
  "priority": "Important"
}
```

The response echoes the task fields and adds `id`, `status`, `last_updated_by_id` and `last_updated_at`. Create returns `Pending` with null update metadata. The legacy field `assigned_caregiver_id` references the responsible shared user, including an eligible family owner. Task types are `medication`, `meal`, `walk`, `visit` and `routine`. Priorities are `Normal` and `Important`. Timezone offsets are normalized to UTC and legacy offset-free datetimes are read as UTC. Supply a date and a time. A legacy medication payload that only supplies its title uses that entered title as the medication name.

Creation and edits return `scheduling_warning: null` or `{"code":"RESPONSIBLE_TIME_CONFLICT","message":"فرد مسئول در این زمان وظیفهٔ دیگری دارد."}`. The warning does not include information about other tasks. On a warning the request has saved successfully, and the user may edit the time. The UI should label medication reminders «یادآوری مصرف داروی تجویزشده توسط پزشک» under DR-04.

**Report D**

```json
{"total":0,"completed":0,"not_completed":0,"pending":0,"missed":0,"needs_follow_up":0,"items":[]}
```

A populated report uses the same keys with task objects in `items`. Task status values are `Pending`, `Completed`, `Missed` and `Needs Follow-up`. The three SRS report categories are `completed`, `not_completed` (pending plus missed) and `needs_follow_up`. Future pending tasks remain pending. A status may be corrected after the scheduled time. Lists and reports accept Gregorian ISO dates in `date` or inclusive `date_from` and `date_to`, interpreted as civil days in `Asia/Tehran`, combined with optional exact `status`. Counts reflect the filtered items. Refresh GET after saving status to read persisted changes.

## Database and backend integration

`kan28_profiles_tasks` extends KAN-27’s `care_schema` revision. It adds `care_contacts` with a required recipient foreign key, phone-length and contact-type constraints, `care_recipients.required_activities`, and medication name and instructions on `daily_tasks`. The new task indexes support profile and responsible-user filtering by scheduled time. Contact mutations serialize per profile in PostgreSQL and acquire the SQLite write lock before checking the last-contact invariant. Profile and contact changes are committed together.

Use the online command `python -m alembic upgrade head` in `backend`. The migration preserves legacy emergency text, creates structured contacts from recognizable numbers, and copies old medication task titles into `medication_name`. Legacy profiles whose text has no recognizable number remain readable, and the family must add a valid contact before editing. The offline SQL form is for initializing a clean database.

- KAN-24 provides `get_current_user`, `require_roles`, and the shared role enum.
- KAN-27 provides the engine, `CareRecipient`, `DailyTask`, and the existing status history trigger.
- KAN-29 provides the accepted service request used to authorize caregiver access and assignments.
- KAN-26 can use the existing shared client to integrate these routes. The current dashboards support login and route guards. The profile and schedule forms are still a cross-team dependency.

## Requirement traceability and verification

| ID | Behavior | Implementation | Evidence | Status |
| --- | --- | --- | --- | --- |
| FR-FAM-01, BR-02, UC-02, TC-002 | Family ownership, profile creation, list, detail and edit | Family router, CareCoordinationService and CareRecipient | `test_profiles_and_contacts`, live profile flow | PASS |
| FR-FAM-02, PBI-02, US-01 | Routine, care needs and activities | Profile schemas, CareRecipient, migration | `test_profiles_and_contacts`, live profile patch | PASS |
| FR-FAM-03, UC-02 alt, TC-002 | Contact management and last-phone invariant | Contacts routes, CareContact and serialized mutations | `test_profiles_and_contacts`, `test_concurrent_contact_removals_keep_one_number`, legacy upgrade | PASS |
| FR-FAM-04, BR-03, UC-03, TC-003 | Family and assigned caregiver medication reminders | CareCoordinationService, DailyTask schemas and model | `test_complete_workflow_on_migrated_database`, live task flow | PASS |
| FR-TASK-01, PBI-03, UC-03, TC-004 | Five task types and date-based retrieval | Tasks router, task schemas and CareRepository | `test_complete_workflow_on_migrated_database`, live task flow | PASS |
| FR-TASK-02, BR-04, UC-03 alt | Mandatory time and assignee, priority, pending and conflict warning | Task validation, service and time-conflict query | `test_complete_workflow_on_migrated_database`, live validation and conflict flow | PASS |
| BR-01, TC-001, TC-019 | JWT, role and object permissions | Existing KAN-24 dependencies and scoped queries | Existing auth/RBAC tests and KAN-28 unauthorized checks | PASS |
| FR-TASK-03, BR-05, UC-07, DR-02, TC-005, US-02 | Post-due execution, corrections, actor and history | Task status service and KAN-27 trigger | `test_complete_workflow_on_migrated_database`, live execution flow | PASS |
| FR-TASK-04, BR-06, PBI-04, AD-02/SD-03 applicable paths | Categorized report, refreshed results and filters | Task report service and routed filters | `test_complete_workflow_on_migrated_database`, live and browser reads | PASS |
| AC-02 applicable task-status prerequisite | Pending before execution and persisted updates after the due time | Task schemas and service | Live timing and status checks | PASS |
| AC-02 alert delivery, FR-TASK-05/06, BR-10, TC-006, US-03 | Automated reminders and overdue delivery | Existing scheduler outside KAN-28 scope | Outside this story’s acceptance run | OUT OF SCOPE |
| DR-04 frontend label | Non-therapeutic reminder wording in the medication form | Frontend integration contract | KAN-26 form unavailable | BLOCKED |
| Jira acceptance | Verify against the live issue | Project Jira | Live issue inaccessible from the session | BLOCKED |

## Test evidence and files

- Baseline backend suite passed 6 tests. The final backend suite passed 9 with no failed or skipped tests on Windows and Python 3.13.5. Run `python -m pytest -q -p no:cacheprovider tests` and `python -m compileall -q app migrations tests` from `backend`. Startup migration and legacy contact and medication backfill were verified with SQLite.
- Live verification used Uvicorn, HTTPX and a fresh isolated SQLite file. The report contained 6 tasks, 1 completed, 3 pending, 1 missed and 1 needing follow-up. Pending and missed totaled 4. Ownership, assignment, invalid inputs, time conflict, correction and subsequent retrieval were exercised.
- Browser smoke used the existing Vite frontend and headless Chrome. Family and caregiver logged in with the live API, reached their respective routes and read authorized KAN-28 data. The caregiver could not retrieve contact records. The family created and removed an extra contact through the shared client, including the empty `204` response.
- PostgreSQL schema SQL generated with `python -m alembic upgrade head --sql` passed on PGlite for clean initialization, foreign keys, phone length, medication persistence and status history. Online backfill was exercised on SQLite.
- The frontend build includes TypeScript checking. Run `npm run build` and `npm run lint` from `frontend`. The existing lint warning is in `AuthContext.tsx`.

| Files | Purpose |
| --- | --- |
| `backend/app/api/routers/family.py`, `tasks.py` | Profile, contact, task and report endpoints |
| `backend/app/schemas/care.py` | Validation and API response shapes |
| `backend/app/services/care_service.py` | Ownership, assignments, execution, contact rules and reporting |
| `backend/app/repositories/care_repo.py` | Filtered queries and transaction locking |
| `backend/app/models/domain.py`, `backend/migrations/versions/kan28_profiles_tasks.py` | Shared database model and forward migration |
| `backend/tests/test_kan28.py`, `backend/tests/test_database.py` | Acceptance, authorization, concurrency and legacy migration |
| `frontend/src/services/apiClient.ts` | Compatibility with empty contact removal response |
| `docs/api-contract.md`, `docs/kan-28.md`, `docs/architecture/erd.md`, `docs/architecture/erd.svg` | API contract, traceability and updated schema |

The implementation was derived from the supplied final Vision, SRS, UML and Risk documents, Phase 2 brief, C4 diagrams, roadmap and repository. No separate original brief was available in the workspace.
