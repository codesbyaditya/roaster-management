# RosterIQ — Smart Roster Management System

**DataStraw Tech Internship Assessment Submission**

RosterIQ is a full-stack workforce and monthly roster management application built for multi-brand D2C customer experience and operations teams. It replaces error-prone spreadsheets with a relational operations model, constraint-validated monthly scheduling, conflict detection, ranked backup recommendations, multi-strategy plan comparisons, approval workflows, notifications, and CSV/Excel/PDF exports.

---

## 1. Business Problem

D2C operations agencies manage support and back-office queues (**Customer Support [CS]**, **Abandoned Cart Conversion [ACC]**, **Retention [RET]**, **Non-Delivery Report [NDR]**) across dozens of brands and operational pods:
- **~80% of brands** rely on a single dedicated specialist covering all processes for that brand; any weekly off or leave leaves the brand uncovered unless a backup is arranged.
- **~20% of brands** use 2–3 specialists (either split by process or sharing a multi-staff queue).
- Different processes within the **same brand** follow different operating calendars (e.g., CS 365 days/year, ACC excluding public holidays, Retention Mon–Fri).
- Managers must distinguish **hard constraints** (approved leaves, configured weekly offs, process eligibility, incompatible cross-brand allocations) from **soft preferences** (preferred weekly-off day, consecutive-day targets, workload balance) and surface every gap clearly before publishing.

---

## 2. Main Features

- **Organization & Resource Management:** Full CRUD for Employees (32 seeded), Operational Pods & Pod Leads (4 pods), Brands (16 seeded), Processes (CS, ACC, RET, NDR + dynamic custom processes), and `Employee → Brand → Process` assignments (`primary`, `shared`, `backup`, allocation %).
- **Granular Working Calendars:** Per-brand-process working weekdays (`Mon–Sun`), Sunday policies (`working`, `off`, `reduced`), Public Holiday policies (`working`, `off`, `optional`), min/max staffing, and daily hours.
- **Leaves & Availability:** Weekly-off patterns, planned/sick/casual leaves, comp-offs, temporary unavailability, public holidays, and leave approval/rejection with automatic impact revalidation on existing rosters.
- **Monthly Roster Generation & Comparison:**
  - Supports **OR-Tools CP-SAT** (when native runtime is present) and a **deterministic MRV + fairness constraint solver** (`deterministic_constraint_solver`).
  - **Compare Roster Plans** evaluates 3 strategies side-by-side (`Plan A: Max Coverage`, `Plan B: Weekly-Off Distribution`, `Plan C: Balanced Workload & Preferences`) with fairness metrics.
- **5 Operational Roster Views:** Company-wide grid, Pod-wise, Brand-wise, Process-wise, and Employee-wise views plus Fairness Summary.
- **Conflict Detection & Explanations:** Categorized conflicts (`Critical Conflicts`, `Coverage Gaps`, `Employee Conflicts`, `Preference Violations`, `Warnings`), blocking-publish flags, and deterministic **Explain This Conflict** guidance.
- **Backup Recommendation Engine:** Ranks eligible candidates by availability, pod affinity, brand familiarity, monthly/weekly load, and cross-brand impact preview before manager confirmation and targeted revalidation.
- **Approval Workflow & Notifications:** `Generated → Validated → Pending Approval → Approved → Published` (plus `Rejected` with reason). Unresolved blocking conflicts strictly block submission, approval, and publishing. Includes an in-app Notification Centre and detailed Audit Trail.
- **Exports:** Working CSV and Excel (`.xlsx`) downloads for Company, Employee, Brand, Process Coverage, and Conflicts views, plus printable PDF report layout.

---

## 3. Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router v6, Recharts, Lucide React |
| **Backend** | Python 3.12, FastAPI, SQLAlchemy 2.x, Pydantic v2, Alembic, OpenPyXL |
| **Scheduling** | OR-Tools CP-SAT (optional native) + Deterministic MRV & Fairness Constraint Solver |
| **Database** | PostgreSQL-ready schema (15 tables via Alembic); SQLite fallback (`sqlite:///./rosteriq.db`) for zero-setup local execution |
| **Testing** | Pytest + FastAPI `TestClient` (`httpx`), TypeScript `tsc -b` + Vite production build |

---

## 4. Architecture & Project Structure

```text
rosteriq/
  backend/
    alembic/                # Schema migrations (initial + Day 2 workflow/notifications)
    app/
      api/                  # FastAPI routers (employees, pods, brands, processes, assignments,
                            # availability, roster, dashboard, notifications, exports)
      database/             # SQLAlchemy engine & session management
      models/               # 15 normalized relational tables
      scheduling/           # engine.py (CP-SAT + deterministic solver + compare)
                            # services.py (revalidation, repair, backup ranking, fairness)
      schemas/              # Pydantic v2 request/response models
      utils/                # Audit log & notification helpers
    seed/seed_data.py       # Deterministic 32-employee, 4-pod, 16-brand dataset
    tests/                  # Automated integration & constraint verification tests
    Dockerfile
  frontend/
    src/
      components/           # UI primitives, ToastProvider, BackupModal, ConfirmModal
      layouts/              # Persistent Navy Sidebar + Notification Bell header
      pages/                # 11 operational modules
      services/api.ts       # Typed API client
      types/index.ts        # TypeScript domain interfaces
    Dockerfile & nginx.conf
    vercel.json
  docker-compose.yml        # PostgreSQL 16 + Backend + Frontend
  render.yaml               # Render Blueprint for cloud deployment
  .env.example
```

---

## 5. Database Model & Relationships

15 relational tables enforced with foreign keys, unique constraints, and indexes:
1. `pods` (`lead_employee_id` FK → `employees.id`)
2. `employees` (`pod_id` FK → `pods.id`)
3. `employee_eligible_processes` (M2M association between `employees` and `processes`)
4. `brands` (`pod_id` FK → `pods.id`)
5. `processes` (`CS`, `ACC`, `RET`, `NDR`, custom)
6. `brand_processes` (unique `(brand_id, process_id)`)
7. `working_rules` (1:1 with `brand_processes`: weekday booleans, Sunday policy, public holiday policy, `min_staffing`, `max_staffing`, hours)
8. `assignments` (`employee_id`, `brand_id`, `process_id`, `brand_process_id`, `assignment_role`, `allocation_percentage`)
9. `employee_availability` (recurring weekly offs, comp-off dates, temporary unavailability)
10. `leaves` (`planned`, `sick`, `casual`, `comp_off`, `status`: `pending`/`approved`/`rejected`)
11. `public_holidays`
12. `roster_runs` (month, year, scope, strategy, version, lifecycle status, coverage metrics, approval/publish metadata)
13. `roster_assignments` (daily employee shift statuses, brand/process allocations, hours, `is_manual_override`)
14. `roster_conflicts` (category, severity, `blocks_publishing`, `ai_explanation`, `suggested_resolution`, `is_resolved`)
15. `audit_logs` & `notifications` (full change history with `previous_value`/`new_value`/`reason` and user alerts)

---

## 6. Scheduling Engine & Constraints

- **Hard Constraints (never violated by solver):**
  - No scheduling on `approved` leaves, comp-offs, temporary unavailability, or configured weekly offs.
  - Process eligibility strictly enforced (`employee_eligible_processes`).
  - Process operating calendars (`works_mon..works_sun`, `sunday_policy`, `public_holiday_policy`) strictly respected.
  - Same-brand multi-process compatibility: a specialist assigned to CS + ACC + NDR on one brand covers all three simultaneously.
  - Cross-brand daily allocation cap: distinct brands covered on the same day cannot exceed 100% combined allocation.
  - Rolling 7-day working-day cap (`workload_limit // 8`).
- **Soft Constraints (optimized by strategy):**
  - Primary owners preferred over shared/backup staff (`max_coverage`).
  - Weekly-off and Sunday rotation fairness (`weekly_off_fairness`).
  - Weekly-off preferences, consecutive working day limits, and monthly load balance (`balanced_preferences`).

---

## 7. Setup & Running Locally

### Environment Variables
See [`.env.example`](.env.example).
- `DATABASE_URL`: PostgreSQL connection string (`postgresql+psycopg2://...`) or SQLite (`sqlite:///./rosteriq.db`).
- `CORS_ORIGINS`: Comma-separated allowed frontend origins.
- `VITE_API_BASE_URL`: Frontend API base URL (default `/api` for Vite proxy or `http://localhost:8000/api`).

### Backend Setup & Seed
```bash
cd rosteriq/backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m seed.seed_data
uvicorn app.main:app --reload --port 8000
```
Swagger API Docs: `http://127.0.0.1:8000/docs`

### Frontend Setup
```bash
cd rosteriq/frontend
npm install
npm run dev
```
Open `http://localhost:5173`

### Docker Compose (PostgreSQL + Backend + Frontend)
```bash
cd rosteriq
docker compose up --build
```
Open `http://localhost:8080`

---

## 8. Testing Instructions

```bash
# Backend integration & scheduling constraint tests
cd rosteriq/backend
pytest -v

# Frontend TypeScript check & production build
cd rosteriq/frontend
npm run build
```

---

## 9. Demo Mode Notice

No login wall is configured for assessment convenience. Actions in the audit trail and approval workflow are attributed to `Demo Operations Manager` and `Demo Pod Lead`.

---

## 10. Known Limitations

- **OR-Tools Native Runtime on Windows:** On Windows hosts lacking the Visual C++ Redistributable required by `ortools` (`abseil_dll.dll`), `app/scheduling/engine.py` automatically falls back to `deterministic_constraint_solver`. Both engines enforce the same hard/soft constraints; Linux/Docker containers with VC++/glibc run CP-SAT natively.
- **Public Deployment:** Render (`render.yaml`), Vercel (`frontend/vercel.json`), and Docker Compose (`docker-compose.yml`) configurations are included and ready, though live cloud credentials/accounts were not provisioned in this local environment.

---

## 11. Design Decisions and Problem-Solving Approach

### 1. How did you model employees, brands, processes, pods, and their relationships?
Each entity has its own normalized SQLAlchemy table (`employees`, `pods`, `brands`, `processes`). Pods link to employees (`employees.pod_id`) and have a designated `lead_employee_id`. Brands link to a pod and connect to processes through `brand_processes`, which holds a 1:1 `working_rules` record so each brand-process pair has its own operating calendar and staffing thresholds. Employee skills are stored relationally in `employee_eligible_processes`, and operational responsibilities are stored in `assignments` (`Employee → Brand → Process`) with `primary`, `shared`, and `backup` roles plus `allocation_percentage`.

### 2. How does your system generate a roster and determine whether it satisfies the required constraints?
First, `_load_scheduling_context` reads active brands, brand-process working rules, public holidays, approved/pending leaves, availability blocks, employee eligibility, and assignments from the database. For every day of the month, the scheduler evaluates which processes operate, eliminates unavailable employees, and assigns eligible staff using Minimum-Remaining-Values (scarcest single-resource queues first) while obeying rolling weekly capacity and cross-brand allocation limits. Next, `_evaluate_schedule` / `revalidate_roster` independently audits every scheduled shift and every required operating slot, generating categorized `RosterConflict` records with `blocks_publishing=True` if any hard constraint or minimum staffing requirement is violated.

### 3. How did you handle the difference between single-resource brands and brands with multiple employees?
For single-resource brands (~81% of seeded brands), one primary specialist handles multiple processes (e.g., CS + ACC + NDR) for that brand. Our solver treats multiple processes within the **same brand** as compatible on the same working day (costing only that brand's allocation), while capping **distinct brands** worked on the same day at 100% total allocation. For multi-resource brands, the solver supports both separate process specialists and shared multi-staff queues (`min_staffing >= 2`).

### 4. What happens when an employee manages all processes for a brand but is unavailable on a required working day?
Hard constraints forbid scheduling an employee on an approved leave, comp-off, or configured weekly off. If the brand has no backup employee available, the scheduler leaves that slot uncovered and flags a `critical` `no_available_employee` conflict (which blocks publishing). The manager can then open **Find Backup** on that conflict or brand view, inspect ranked eligible candidates with cross-brand impact previews, confirm a replacement, and automatically revalidate the roster.

### 5. How does your system handle conflicting requirements or insufficient staffing?
The system never hides invalid schedules. Hard constraints cannot be overridden; soft preferences (such as preferred weekly-off day) yield when required for client coverage and emit non-blocking `preference_violation` notices. Insufficient staffing creates `understaffed` or `no_available_employee` blocking conflicts, sets the roster status to `generated` (blocking submission, approval, and publishing), and offers either **Targeted Repair** or manual **Find Backup** resolution.

### 6. Which parts of the process did you automate, and which did you leave under human control? Why?
**Automated:** Operating calendar evaluation, leave/availability filtering, initial monthly schedule generation across 3 strategies, post-change revalidation, conflict detection, deterministic conflict explanations, and ranked backup scoring. **Human-controlled:** Leave approvals/rejections, confirming backup reassignments (with impact preview), manual cell overrides, rejection reasons, and final roster approval/publishing. Keeping human sign-off on cross-brand moves and publishing prevents silent side effects on client accounts.

### 7. If the company doubled its team and brand count, what would you change about your solution?
At 60–80+ employees and 30+ brands, I would run roster generation and `compare_roster_plans` asynchronously via a task queue (Celery/ARQ + Redis) backed by PostgreSQL with connection pooling, move bulk `RosterAssignment` persistence to `bulk_save_objects`, add server-side pagination and virtualized grid rendering for the monthly matrix, and partition `roster_assignments` queries by `roster_run_id` and date range.

### 8. If you had one additional week to work on this, what would you improve first?
I would add real role-based authentication (separating Pod Lead vs Operations Manager permissions), automated "what-if" leave simulation before a manager clicks Approve, shift-swap self-service requests for employees, and an email/Slack notification dispatcher for published schedule updates.
