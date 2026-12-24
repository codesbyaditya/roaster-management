from collections import defaultdict
from datetime import date
from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database import get_db
from app.models import (
    AuditLog,
    Brand,
    Employee,
    Leave,
    Pod,
    Process,
    RosterAssignment,
    RosterConflict,
    RosterRun,
    User,
)
from app.schemas import AuditLogOut, DashboardSummaryOut, LeaveOut
from app.utils.security import require_roles
from seed.seed_data import reset_and_seed

router = APIRouter(tags=["Dashboard & Reports"])


@router.get("/dashboard/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(db: Session = Depends(get_db)):
    today = date.today()

    total_employees = db.query(Employee).count()
    active_employees = db.query(Employee).filter(Employee.employment_status == "active").count()
    total_brands = db.query(Brand).count()
    active_brands = db.query(Brand).filter(Brand.operational_status == "active").count()
    total_processes = db.query(Process).filter(Process.is_active.is_(True)).count()
    total_pods = db.query(Pod).filter(Pod.is_active.is_(True)).count()

    latest_run = (
        db.query(RosterRun)
        .order_by(RosterRun.id.desc())
        .first()
    )

    working_today = 0
    on_leave_today = 0
    weekly_offs_today = 0
    coverage_pct = 0.0
    unresolved_gaps = 0
    critical_conflicts_count = 0
    brands_insufficient = 0
    brand_coverage_chart: list[dict] = []
    critical_warnings: list[dict] = []
    pending_leave_requests = db.query(Leave).filter(Leave.status == "pending").count()

    if latest_run:
        coverage_pct = latest_run.coverage_percentage
        unresolved_gaps = (
            db.query(RosterConflict)
            .filter(
                RosterConflict.roster_run_id == latest_run.id,
                RosterConflict.is_resolved.is_(False),
                RosterConflict.conflict_type.in_(["no_available_employee", "understaffed", "leave_conflict"]),
            )
            .count()
        )
        critical_conflicts_count = (
            db.query(RosterConflict)
            .filter(
                RosterConflict.roster_run_id == latest_run.id,
                RosterConflict.is_resolved.is_(False),
                RosterConflict.severity == "critical",
            )
            .count()
        )
        today_rows = (
            db.query(RosterAssignment)
            .filter(
                RosterAssignment.roster_run_id == latest_run.id,
                RosterAssignment.assignment_date == today,
            )
            .all()
        )
        # Count distinct employees per status today
        working_emps = {r.employee_id for r in today_rows if r.shift_status == "working"}
        leave_emps = {r.employee_id for r in today_rows if r.shift_status in ("leave", "comp_off")}
        off_emps = {r.employee_id for r in today_rows if r.shift_status in ("weekly_off", "holiday_off")}
        working_today = len(working_emps)
        on_leave_today = len(leave_emps)
        weekly_offs_today = len(off_emps)

        # Fallback if today isn't inside latest_run's month: use average daily working from run
        if not today_rows:
            all_run_rows = (
                db.query(RosterAssignment)
                .filter(RosterAssignment.roster_run_id == latest_run.id)
                .all()
            )
            if all_run_rows:
                first_day = min(r.assignment_date for r in all_run_rows)
                working_today = len({r.employee_id for r in all_run_rows if r.assignment_date == first_day and r.shift_status == "working"})
                on_leave_today = len({r.employee_id for r in all_run_rows if r.assignment_date == first_day and r.shift_status in ("leave", "comp_off")})
                weekly_offs_today = len({r.employee_id for r in all_run_rows if r.assignment_date == first_day and r.shift_status in ("weekly_off", "holiday_off")})

        # Brand coverage chart using conflicts vs covered
        from app.api.roster import _build_coverage_breakdown

        run_with_assign = (
            db.query(RosterRun)
            .options(joinedload(RosterRun.assignments))
            .filter(RosterRun.id == latest_run.id)
            .first()
        )
        if run_with_assign:
            breakdown = _build_coverage_breakdown(db, run_with_assign)
            brand_agg: dict[str, dict] = defaultdict(lambda: {"required": 0, "covered": 0})
            for row in breakdown:
                brand_agg[row.brand_name]["required"] += row.required_slots
                brand_agg[row.brand_name]["covered"] += row.covered_slots
            for b_name, vals in brand_agg.items():
                pct = round((vals["covered"] / vals["required"]) * 100, 1) if vals["required"] else 100.0
                if vals["covered"] < vals["required"]:
                    brands_insufficient += 1
                brand_coverage_chart.append(
                    {
                        "brand": b_name,
                        "coverage": pct,
                        "required": vals["required"],
                        "covered": vals["covered"],
                    }
                )

        # Critical warnings
        top_conflicts = (
            db.query(RosterConflict)
            .options(joinedload(RosterConflict.brand), joinedload(RosterConflict.process))
            .filter(
                RosterConflict.roster_run_id == latest_run.id,
                RosterConflict.is_resolved.is_(False),
            )
            .order_by(RosterConflict.severity, RosterConflict.conflict_date)
            .limit(8)
            .all()
        )
        for c in top_conflicts:
            critical_warnings.append(
                {
                    "id": c.id,
                    "date": c.conflict_date.isoformat(),
                    "severity": c.severity,
                    "type": c.conflict_type,
                    "brand": c.brand.name if c.brand else None,
                    "process": c.process.code if c.process else None,
                    "description": c.description,
                    "resolution": c.suggested_resolution,
                }
            )

    pods = db.query(Pod).options(joinedload(Pod.employees), joinedload(Pod.brands)).order_by(Pod.code).all()
    pod_distribution = [
        {
            "pod": p.name,
            "code": p.code,
            "employees": len([e for e in p.employees if e.employment_status == "active"]),
            "brands": len([b for b in p.brands if b.operational_status == "active"]),
        }
        for p in pods
    ]

    upcoming_leave_rows = (
        db.query(Leave)
        .options(joinedload(Leave.employee).joinedload(Employee.pod))
        .filter(Leave.end_date >= today, Leave.status.in_(["approved", "pending"]))
        .order_by(Leave.start_date)
        .limit(8)
        .all()
    )
    upcoming_leaves = [
        LeaveOut(
            id=lv.id,
            employee_id=lv.employee_id,
            employee_code=lv.employee.employee_code if lv.employee else "",
            employee_name=lv.employee.full_name if lv.employee else "",
            pod_name=lv.employee.pod.name if lv.employee and lv.employee.pod else None,
            leave_type=lv.leave_type,
            start_date=lv.start_date,
            end_date=lv.end_date,
            status=lv.status,
            reason=lv.reason,
            reviewed_by=lv.reviewed_by,
            reviewed_at=lv.reviewed_at,
            created_at=lv.created_at,
        )
        for lv in upcoming_leave_rows
    ]

    recent_logs = (
        db.query(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(10).all()
    )
    recent_activity = [
        {
            "id": l.id,
            "entity_type": l.entity_type,
            "action": l.action,
            "actor": l.actor,
            "summary": l.summary,
            "created_at": l.created_at.isoformat(),
        }
        for l in recent_logs
    ]

    return DashboardSummaryOut(
        total_employees=total_employees,
        active_employees=active_employees,
        active_brands=active_brands,
        total_brands=total_brands,
        total_processes=total_processes,
        total_pods=total_pods,
        employees_working_today=working_today,
        employees_on_leave_today=on_leave_today,
        weekly_offs_today=weekly_offs_today,
        employees_unavailable_today=on_leave_today + weekly_offs_today,
        pending_leave_requests=pending_leave_requests,
        brands_insufficient_staffing=brands_insufficient,
        latest_roster_status=latest_run.status if latest_run else None,
        coverage_percentage=coverage_pct,
        unresolved_coverage_gaps=unresolved_gaps,
        critical_conflicts_count=critical_conflicts_count,
        latest_roster_id=latest_run.id if latest_run else None,
        latest_roster_name=latest_run.name if latest_run else None,
        brand_coverage_chart=brand_coverage_chart,
        pod_distribution=pod_distribution,
        upcoming_leaves=upcoming_leaves,
        recent_activity=recent_activity,
        critical_warnings=critical_warnings,
    )


@router.get("/reports/workload")
def get_workload_report(roster_run_id: int | None = None, db: Session = Depends(get_db)):
    run = (
        db.query(RosterRun).filter(RosterRun.id == roster_run_id).first()
        if roster_run_id
        else db.query(RosterRun).order_by(RosterRun.id.desc()).first()
    )
    if not run:
        return {"roster_run": None, "employee_workload": []}

    rows = (
        db.query(RosterAssignment)
        .options(joinedload(RosterAssignment.employee).joinedload(Employee.pod))
        .filter(RosterAssignment.roster_run_id == run.id)
        .all()
    )
    stats: dict[int, dict] = {}
    for ra in rows:
        if ra.employee_id not in stats:
            stats[ra.employee_id] = {
                "employee_id": ra.employee_id,
                "employee_code": ra.employee.employee_code if ra.employee else "",
                "employee_name": ra.employee.full_name if ra.employee else "",
                "pod_name": ra.employee.pod.name if ra.employee and ra.employee.pod else "",
                "working_days_set": set(),
                "weekly_off_days": set(),
                "not_required_days": set(),
                "leave_days": set(),
                "holiday_days": set(),
                "total_hours": 0.0,
            }
        s = stats[ra.employee_id]
        if ra.shift_status == "working":
            s["working_days_set"].add(ra.assignment_date)
            s["total_hours"] += ra.hours
        elif ra.shift_status == "weekly_off":
            s["weekly_off_days"].add(ra.assignment_date)
        elif ra.shift_status == "not_required":
            s["not_required_days"].add(ra.assignment_date)
        elif ra.shift_status in ("leave", "comp_off", "unavailable"):
            s["leave_days"].add(ra.assignment_date)
        elif ra.shift_status == "holiday_off":
            s["holiday_days"].add(ra.assignment_date)

    employee_workload = [
        {
            "employee_id": s["employee_id"],
            "employee_code": s["employee_code"],
            "employee_name": s["employee_name"],
            "pod_name": s["pod_name"],
            "working_days": len(s["working_days_set"]),
            "weekly_off_days": len(s["weekly_off_days"]),
            "not_required_days": len(s["not_required_days"]),
            "leave_days": len(s["leave_days"]),
            "holiday_days": len(s["holiday_days"]),
            "total_hours": round(s["total_hours"], 1),
        }
        for s in sorted(stats.values(), key=lambda x: x["employee_code"])
    ]
    return {
        "roster_run": {
            "id": run.id,
            "name": run.name,
            "month": run.month,
            "year": run.year,
            "coverage_percentage": run.coverage_percentage,
        },
        "employee_workload": employee_workload,
    }


@router.get("/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(
    limit: int = 50,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    return db.query(AuditLog).order_by(AuditLog.id.desc()).limit(limit).all()


@router.post("/system/reset-seed")
def system_reset_seed(
    x_admin_reset_key: str | None = Header(default=None),
    _user: User = Depends(require_roles("operations_manager")),
):
    settings = get_settings()
    if settings.APP_ENV == "production":
        if not settings.ADMIN_RESET_KEY or x_admin_reset_key != settings.ADMIN_RESET_KEY:
            raise HTTPException(
                status_code=403,
                detail="Database reset is disabled in production without a valid X-Admin-Reset-Key.",
            )
    summary = reset_and_seed()
    return {"message": "Database reset and reseeded successfully", "summary": summary}
