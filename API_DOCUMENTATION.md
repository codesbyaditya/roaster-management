# RosterIQ — API Documentation

Base URL: `http://localhost:8000/api` (interactive OpenAPI/Swagger available at `http://localhost:8000/docs`).

## Health & System
- `GET /health` — Service health check.
- `GET /api/dashboard/summary` — Live KPIs, brand coverage chart, pod distribution, upcoming leaves, critical warnings, and recent activity.
- `GET /api/reports/workload?roster_run_id={id}` — Employee working days, offs, leaves, and hours report.
- `GET /api/audit-logs?limit=50` — Detailed audit trail (`actor`, `action`, `previous_value`, `new_value`, `reason`).
- `POST /api/system/reset-seed` — Reset schema and reseed baseline 32-employee dataset.

## Employees & Pods
- `GET /api/employees?search=&pod_id=&brand_id=&process_id=&status=`
- `GET /api/employees/{id}`, `POST /api/employees`, `PUT /api/employees/{id}`, `DELETE /api/employees/{id}` (soft deactivate; `?hard=true` to delete)
- `GET /api/pods`, `GET /api/pods/{id}`, `POST /api/pods`, `PUT /api/pods/{id}`

## Brands, Processes & Working Rules
- `GET /api/brands?pod_id=`, `GET /api/brands/{id}`, `POST /api/brands`, `PUT /api/brands/{id}`
- `POST /api/brands/{brand_id}/processes` — Attach process + working rule to brand
- `PUT /api/brand-processes/{bp_id}/working-rule` — Update calendar, Sunday/holiday policy, staffing limits (triggers active roster revalidation)
- `GET /api/processes`, `POST /api/processes`, `PUT /api/processes/{id}`

## Resource Allocation
- `GET /api/assignments?employee_id=&brand_id=&process_id=&active_only=`
- `POST /api/assignments`, `PUT /api/assignments/{id}`, `DELETE /api/assignments/{id}`

## Leaves, Availability & Public Holidays
- `GET /api/leaves?employee_id=&status=`, `POST /api/leaves`, `PUT /api/leaves/{id}` (approve/reject triggers conflict flagging & roster revalidation)
- `GET /api/availability?employee_id=`, `POST /api/availability`, `DELETE /api/availability/{id}`
- `GET /api/holidays`, `POST /api/holidays`, `DELETE /api/holidays/{id}`

## Roster Generation, Comparison, Backups & Workflow
- `POST /api/roster/generate` — Generate monthly roster (`month`, `year`, `scope_type`, `pod_id`, `strategy`)
- `POST /api/roster/compare` — Compare 3 strategies (`max_coverage`, `weekly_off_fairness`, `balanced_preferences`)
- `GET /api/roster`, `GET /api/roster/{id}`
- `POST /api/roster/{id}/validate` — Revalidate roster against current DB constraints
- `POST /api/roster/{id}/repair` — Targeted repair of invalid/uncovered slots preserving unaffected assignments
- `POST /api/roster/{id}/submit-approval`, `POST /api/roster/{id}/approve`, `POST /api/roster/{id}/reject`, `PUT /api/roster/{id}/publish`
- `GET /api/roster/{id}/backup-recommendations?target_date=YYYY-MM-DD&brand_process_id={bp_id}`
- `POST /api/roster/{id}/apply-backup`
- `PUT /api/roster/assignments/{assignment_id}` — Manual shift override with live validation & revalidation

## Conflicts, Notifications & Exports
- `GET /api/conflicts?roster_run_id=&month=&year=&brand_id=&process_id=&pod_id=&employee_id=&severity=&category=&resolved=`
- `GET /api/conflicts/{id}/explain`, `PUT /api/conflicts/{id}/resolve`
- `GET /api/notifications?unread_only=`, `PUT /api/notifications/{id}/read`, `PUT /api/notifications/read-all`
- `GET /api/exports/roster/{roster_id}?format=csv|xlsx&view=company|employee|brand|process&pod_id=&brand_id=&process_id=&employee_id=`
- `GET /api/exports/conflicts/{roster_id}?format=csv|xlsx`
