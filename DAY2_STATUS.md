# RosterIQ — Day 2 Final Status Report

## Completed Features
1. **Schema & Migrations (`28e8a38914e3`):** Extended `roster_runs` (workflow status, strategy, version, approval/publish/rejection metadata), `roster_conflicts` (category, `blocks_publishing`, `ai_explanation`), `audit_logs` (`previous_value`, `new_value`, `reason`), and added `notifications` table.
2. **Enhanced Scheduling Engine (`backend/app/scheduling/engine.py` & `services.py`):**
   - 3 selectable strategies (`max_coverage`, `weekly_off_fairness`, `balanced_preferences`) + **Compare Roster Plans** (`POST /api/roster/compare`).
   - Non-destructive `revalidate_roster` and targeted `repair_roster` preserving unaffected assignments.
   - Categorized conflict detection + deterministic **Explain This Conflict**.
3. **Backup Employee Recommendation Engine:** Ranks eligible candidates across pods with availability, workload, and cross-brand conflict impact preview (`GET /api/roster/{id}/backup-recommendations`, `POST /api/roster/{id}/apply-backup`).
4. **Approval & Publishing Workflow + Notifications:** `Generated → Validated → Pending Approval → Approved → Published` (+ `Rejected` with reason), strict blocking-conflict publish guard, and live In-App Notification Centre.
5. **All 5 Roster Views + Exports:** Company-wide, Pod-wise, Brand-wise, Process-wise, Employee-wise, Fairness Summary, Compare Plans, CSV & Excel (`.xlsx`) downloads, and Print/PDF support.
6. **Refined Seed Data:** Clean 32-employee, 4-pod, 16-brand, 4-process dataset with 95.83% initial coverage and clear sole-employee & multi-employee demonstration scenarios.
7. **Deployment & Documentation:** Added `Dockerfile`s, `docker-compose.yml`, `render.yaml`, `vercel.json`, `.env.example`, `APPROACH.md`, `API_DOCUMENTATION.md`, updated `README.md` (with all 8 DataStraw answers), and `REQUIREMENTS.md`.

## Incomplete / Out-of-Scope Items
- Live public deployment URL (hosting credentials/accounts not configured locally; deployment manifests ready).
- Full user authentication (lightweight documented demo user mode implemented).

## Known Issues / Environment Notes
- Local execution uses SQLite (`sqlite:///./rosteriq.db`) with `PRAGMA foreign_keys=ON` because PostgreSQL/Docker daemon are not running locally; `docker-compose.yml` and Alembic migrations run on PostgreSQL 16.
- `ortools` native DLL (`abseil_dll.dll`) is unavailable on this local Windows host without VC++ Redistributable, so the engine automatically uses `deterministic_constraint_solver`.

## Verification Summary
- Automated `pytest` suite covers CRUD, leaves, weekly offs, comp-offs, roster generation, plan comparison, backup recommendations, apply-backup revalidation, publish blocking, targeted repair, and CSV/Excel exports.
- Frontend verified with `tsc -b && vite build` and live HTTP smoke testing.
