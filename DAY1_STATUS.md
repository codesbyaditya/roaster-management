# RosterIQ — Day 1 Status Report

## Completed Features
1. **Project Structure & Configuration:** Full `rosteriq/frontend` (React + TypeScript + Vite + Tailwind + TanStack Query + React Router + Recharts) and `rosteriq/backend` (FastAPI + SQLAlchemy 2.x + Pydantic + Alembic) setup with `.env.example`.
2. **Database Schema & Migrations:** All 14 required tables (`employees`, `pods`, `brands`, `processes`, `brand_processes`, `assignments`, `working_rules`, `employee_availability`, `leaves`, `public_holidays`, `roster_runs`, `roster_assignments`, `roster_conflicts`, `audit_logs`) plus relational `employee_eligible_processes` association table, with foreign keys, unique constraints, and indexes. Initial Alembic migration generated and applied.
3. **Sample Seed Dataset (`backend/seed/seed_data.py`):**
   - 32 employees across 4 operational pods (`Pod Alpha`, `Pod Beta`, `Pod Gamma`, `Pod Delta`), each with an assigned Pod Lead.
   - 16 brands: 13 single-resource brands (~81%) and 3 multi-resource brands (`VelvetAura Beauty`, `ApexFit Nutrition`, `UrbanCrate Living`).
   - 4 default processes (`CS`, `ACC`, `RET`, `NDR`) with per-brand-process working rules (`365_days`, `daily_except_holidays`, `mon_sat_no_holidays`, `mon_fri_no_holidays`).
   - Varied weekly-off patterns, public holidays, approved/pending/rejected leaves, comp-offs, temporary unavailability, and an initial generated monthly roster.
4. **Core Management Modules (UI + REST API):**
   - Dashboard with real DB KPIs, Brand Coverage chart, Pod Distribution chart, Upcoming Leaves, Recent Activity, and Critical Warnings.
   - Employees directory with search, pod/brand/process/status filters, add/edit/deactivate, eligible process toggles, and profile modal.
   - Pods & Teams management with pod lead assignment, member management, and pod workload hours.
   - Brands & Processes management with dynamic process creation, brand-process attachment, and granular per-process working rules editor.
   - Resource Allocation Matrix & table supporting `Employee → Brand → Process` with `primary`, `shared`, and `backup` roles.
   - Leaves & Availability module with leave creation, approve/reject workflow, post-generation leave impact detection, weekly-off pattern config, and public holiday management.
5. **Monthly Roster Generator & Views:**
   - Company-wide and Pod-specific monthly generation.
   - Hard constraints (approved leaves, configured weekly offs, eligibility, process calendars, weekly workload caps, cross-brand capacity) and soft constraints (primary role preference, preferred weekly offs, consecutive days, fairness).
   - Views: Company/Employee schedule grid, Pod-wise view, Brand & Process coverage breakdown, Process-wise filter, Conflicts panel, and validated manual cell overrides.
   - Publish/save roster action and Reports workload analytics page.

## Incomplete Features (Planned for Day 2)
- Backup candidate auto-suggestion ranking inside conflict resolution modal.
- CSV / Excel export for generated monthly rosters and reports.
- Automatic one-click roster re-optimization for impacted dates only (partial regeneration).
- Optional AI-assisted natural-language conflict explanations and shift swap recommendations.
- Deployment to public hosting with managed PostgreSQL instance.

## Known Bugs / Environment Notes
1. **OR-Tools Native DLL on Local Windows Host:** `ortools 9.15` wheel requires Visual C++ runtime DLLs (`abseil_dll.dll` dependency) not present on this local Windows machine. The scheduling engine (`app/scheduling/engine.py`) automatically checks `ORTOOLS_AVAILABLE` at import and seamlessly uses the deterministic constraint-satisfying MRV + fairness solver (`deterministic_constraint_solver`) locally while keeping OR-Tools CP-SAT ready for Linux/container environments.
2. **Local Database Fallback:** PostgreSQL and Docker Desktop daemon are not installed/running locally, so `.env` defaults to `sqlite:///./rosteriq.db` (with `PRAGMA foreign_keys=ON` enabled) while `.env.example` and Alembic support PostgreSQL directly.

## API Endpoints Implemented
- `GET /health`
- `GET /api/employees`, `GET /api/employees/{id}`, `POST /api/employees`, `PUT /api/employees/{id}`, `DELETE /api/employees/{id}`
- `GET /api/pods`, `GET /api/pods/{id}`, `POST /api/pods`, `PUT /api/pods/{id}`
- `GET /api/brands`, `GET /api/brands/{id}`, `POST /api/brands`, `PUT /api/brands/{id}`, `POST /api/brands/{brand_id}/processes`, `PUT /api/brand-processes/{bp_id}/working-rule`
- `GET /api/processes`, `POST /api/processes`, `PUT /api/processes/{id}`
- `GET /api/assignments`, `POST /api/assignments`, `PUT /api/assignments/{id}`, `DELETE /api/assignments/{id}`
- `GET /api/leaves`, `POST /api/leaves`, `PUT /api/leaves/{id}`
- `GET /api/availability`, `POST /api/availability`, `DELETE /api/availability/{id}`
- `GET /api/holidays`, `POST /api/holidays`, `DELETE /api/holidays/{id}`
- `POST /api/roster/generate`, `GET /api/roster`, `GET /api/roster/{id}`, `PUT /api/roster/{id}/publish`, `PUT /api/roster/assignments/{assignment_id}`
- `GET /api/conflicts`, `PUT /api/conflicts/{id}/resolve`
- `GET /api/dashboard/summary`, `GET /api/reports/workload`, `GET /api/audit-logs`, `POST /api/system/reset-seed`

## Database Tables Created
1. `pods`
2. `employees` (+ `employee_eligible_processes` M2M association table)
3. `brands`
4. `processes`
5. `brand_processes`
6. `working_rules`
7. `assignments`
8. `employee_availability`
9. `leaves`
10. `public_holidays`
11. `roster_runs`
12. `roster_assignments`
13. `roster_conflicts`
14. `audit_logs`

## Scheduling Logic Implemented
Implemented in `backend/app/scheduling/engine.py`:
- Loads active brands, active brand-process working rules, active assignments, employee eligibility, approved/pending leaves, availability patterns, and public holidays.
- Evaluates daily operating status per brand-process (`works_mon..works_sun`, `sunday_policy`, `public_holiday_policy`).
- Schedules scarcest/single-resource queues first (Minimum Remaining Values), keeping same-brand multi-process duties compatible while enforcing cross-brand capacity (`<= 100%`), weekly working day caps (`workload_limit // 8`), and strict exclusion of approved leaves, comp-offs, temporary unavailability, and configured weekly offs.
- Optimizes primary role priority, preferred weekly offs, consecutive-day limits, and monthly shift fairness.
- Records explicit `RosterConflict` rows with root cause and suggested resolution whenever `assigned_staff < min_staffing` or when approved leaves collide with existing rosters.

## Instructions for Starting the Application
1. **Backend:**
   ```powershell
   cd c:\roaster\rosteriq\backend
   .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
   ```
2. **Frontend:**
   ```powershell
   cd c:\roaster\rosteriq\frontend
   npm.cmd run dev
   ```
3. **Reseed Database (optional):**
   ```powershell
   cd c:\roaster\rosteriq\backend
   .\.venv\Scripts\python.exe -m seed.seed_data
   ```

## Exact Next Steps for Day 2
1. Provision a PostgreSQL instance (Docker or cloud Postgres) and run `alembic upgrade head` against PostgreSQL `DATABASE_URL`.
2. Add smart backup resource recommendations on the Conflicts page (ranking available eligible employees in the same pod by spare weekly capacity).
3. Implement partial/incremental roster re-balancing when a leave is approved after roster publication.
4. Add CSV/Excel export for Monthly Roster and Workload Reports.
5. Add automated frontend E2E smoke tests and deploy backend + frontend to public hosting for submission.
