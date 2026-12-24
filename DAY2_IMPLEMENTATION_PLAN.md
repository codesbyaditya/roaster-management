# RosterIQ — Day 2 Implementation Plan

## Inspection Findings from Day 1
- **Working:** 14-table SQLAlchemy schema + Alembic initial migration, 32-employee / 4-pod / 16-brand / 4-process seed data, core CRUD APIs, deterministic constraint solver, and all 11 React sidebar pages.
- **Gaps Identified:**
  1. Seed data had 2 accidental eligibility mismatches (`EMP-012` on `NDR`, `EMP-019` on `ACC`) and weekday-off mismatches causing 123 baseline gaps instead of clean ~95% coverage with intentional demonstration gaps.
  2. Scheduling engine needs 3 strategy modes (`max_coverage`, `weekly_off_fairness`, `balanced_preferences`) for **Compare Roster Plans**, plus `not_required` / `coverage_gap` clarity and targeted **repair/revalidation** without overwriting unaffected shifts.
  3. Conflict detection needs categories (`critical_conflict`, `coverage_gap`, `employee_conflict`, `preference_violation`, `warning`), `blocks_publishing`, deterministic **"Explain This Conflict"**, and detection of working-rule changes & manual edit impacts.
  4. Missing **Backup Employee Recommendation Engine** (ranking eligible candidates by availability, pod/brand affinity, workload balance, and cross-brand impact preview + confirm-to-apply + revalidation).
  5. Missing **6-stage Approval & Publishing Workflow** (`draft → generated → validated → pending_approval → approved → published`, plus `rejected` with reason and blocking-conflict guard).
  6. Missing **In-App Notifications Centre** (`notifications` table + bell popover).
  7. Missing **CSV & Excel Exports** for Company, Employee, Brand, Process, and Conflicts views, plus printable PDF report view.
  8. Missing deployment configs (`Dockerfile`, `docker-compose.yml`, `render.yaml`, `vercel.json`) and complete documentation (`APPROACH.md`, `API_DOCUMENTATION.md`, `DAY2_STATUS.md`, updated `README.md` & `REQUIREMENTS.md`).

## Execution Checklist
- [ ] **Phase A (Schema & Migrations):** Add `notifications` table; extend `roster_runs` (lifecycle workflow, version, strategy, rejection reason, timestamps), `roster_conflicts` (category, blocks_publishing, ai_explanation), and `audit_logs` (previous_value, new_value, reason); generate and apply Alembic migration.
- [ ] **Phase B (Scheduling Engine & Plans):** Add strategy profiles (`max_coverage`, `weekly_off_fairness`, `balanced_preferences`), `compare_roster_plans`, `revalidate_roster`, and `repair_roster` (targeted gap repair preserving unaffected assignments); detect all 12 conflict types + deterministic explanations.
- [ ] **Phase C (Backup Recommendations & Change Impact):** Implement candidate ranking + impact preview + apply-backup with revalidation; auto-flag working-rule & availability changes against active rosters.
- [ ] **Phase D (Workflow, Notifications, Exports):** Implement 6-stage roster lifecycle endpoints, notification endpoints, and CSV/Excel (`openpyxl`) export endpoints.
- [ ] **Phase E (Seed Data Refinement):** Fix accidental eligibility mismatches and align baseline weekly-offs so baseline roster demonstrates ~95% coverage, realistic sole-employee-unavailable scenario, and multi-employee resilience.
- [ ] **Phase F (Frontend Upgrades):** Upgrade `MonthlyRosterPage` (5 views: Company, Pod, Brand, Process, Employee + Compare Plans + Fairness Summary + Approval Workflow + Backup Recommendations + Exports), `ConflictsPage` (categorized sections, filters, Explain Conflict, Find Backup), `DashboardPage` (full Day 2 metrics), `AppLayout` (Notification bell), global Toasts & Confirm dialogs, and `ReportsPage` (CSV/Excel/Print PDF).
- [ ] **Phase G (Deployment & Docs):** Add Docker/Render/Vercel configs, update `README.md` (with all 8 DataStraw answers), `REQUIREMENTS.md`, `APPROACH.md`, `API_DOCUMENTATION.md`, `DAY2_STATUS.md`.
- [ ] **Phase H (Testing & E2E Verification):** Expand `pytest` suite covering all Day 2 features, build frontend, start live servers, and verify all workflows including sole-employee-unavailable, multi-employee coverage, publish blocking, backups, and exports.
