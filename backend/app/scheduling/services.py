import calendar
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session, joinedload

from app.models import (
    Assignment,
    Brand,
    BrandProcess,
    Employee,
    EmployeeAvailability,
    Leave,
    PublicHoliday,
    RosterAssignment,
    RosterConflict,
    RosterRun,
)
from app.scheduling.engine import (
    WEEKDAY_MAP,
    _does_process_operate,
    _get_min_staffing,
    _get_non_working_reason,
    _load_scheduling_context,
    build_conflict_explanation,
)
from app.utils.audit import record_audit
from app.utils.notifications import create_notification


def build_fairness_summary(run: RosterRun, employees: list[Employee]) -> list[dict[str, Any]]:
    by_emp: dict[int, dict[str, set[date] | float]] = defaultdict(
        lambda: {
            "working": set(),
            "weekly_off": set(),
            "not_required": set(),
            "leave": set(),
            "comp_off": set(),
            "holiday_off": set(),
            "hours": 0.0,
        }
    )
    for ra in run.assignments:
        bucket = by_emp[ra.employee_id]
        if ra.shift_status == "working":
            bucket["working"].add(ra.assignment_date)  # type: ignore
            bucket["hours"] = float(bucket["hours"]) + ra.hours
        elif ra.shift_status == "weekly_off":
            bucket["weekly_off"].add(ra.assignment_date)  # type: ignore
        elif ra.shift_status == "not_required":
            bucket["not_required"].add(ra.assignment_date)  # type: ignore
        elif ra.shift_status in ("leave", "unavailable"):
            bucket["leave"].add(ra.assignment_date)  # type: ignore
        elif ra.shift_status == "comp_off":
            bucket["comp_off"].add(ra.assignment_date)  # type: ignore
        elif ra.shift_status == "holiday_off":
            bucket["holiday_off"].add(ra.assignment_date)  # type: ignore

    rows = []
    work_counts = [len(by_emp[e.id]["working"]) for e in employees]  # type: ignore
    avg_w = (sum(work_counts) / len(work_counts)) if work_counts else 0.0

    for e in employees:
        b = by_emp[e.id]
        w_cnt = len(b["working"])  # type: ignore
        flag = "balanced"
        if avg_w > 0:
            if w_cnt >= avg_w + 3:
                flag = "high_load"
            elif w_cnt <= max(0, avg_w - 4):
                flag = "low_load"
        rows.append(
            {
                "employee_id": e.id,
                "employee_code": e.employee_code,
                "employee_name": e.full_name,
                "pod_name": e.pod.name if e.pod else "Unassigned",
                "working_days": w_cnt,
                "weekly_off_days": len(b["weekly_off"]),  # type: ignore
                "not_required_days": len(b["not_required"]),  # type: ignore
                "leave_days": len(b["leave"]),  # type: ignore
                "comp_off_days": len(b["comp_off"]),  # type: ignore
                "holiday_days": len(b["holiday_off"]),  # type: ignore
                "total_hours": round(float(b["hours"]), 1),
                "load_flag": flag,
            }
        )
    return rows


def revalidate_roster(
    db: Session,
    roster_run_id: int,
    actor: str = "Operations Manager",
    reason: str | None = None,
) -> RosterRun:
    run = (
        db.query(RosterRun)
        .options(
            joinedload(RosterRun.assignments),
            joinedload(RosterRun.conflicts),
        )
        .filter(RosterRun.id == roster_run_id)
        .first()
    )
    if not run:
        raise ValueError("Roster run not found")

    ctx = _load_scheduling_context(db, run.month, run.year, run.scope_type, run.pod_id)
    dates: list[date] = ctx["dates"]
    active_bps: list[BrandProcess] = ctx["active_bps"]
    emp_by_id: dict[int, Employee] = ctx["emp_by_id"]
    eligible_proc_map = ctx["eligible_proc_map"]
    approved_leave_dates = ctx["approved_leave_dates"]
    pending_leave_dates = ctx["pending_leave_dates"]
    hard_weekly_offs = ctx["hard_weekly_offs"]
    comp_off_dates = ctx["comp_off_dates"]
    temp_unavail_dates = ctx["temp_unavail_dates"]
    holiday_dates = ctx["holiday_dates"]
    bp_all_assignments = ctx["bp_all_assignments"]

    # Map existing assignments in run
    working_by_bp_day: dict[tuple[int, date], list[RosterAssignment]] = defaultdict(list)
    working_by_emp_day: dict[tuple[int, date], list[RosterAssignment]] = defaultdict(list)
    for ra in run.assignments:
        if ra.shift_status == "working":
            if ra.brand_process_id is not None:
                working_by_bp_day[(ra.brand_process_id, ra.assignment_date)].append(ra)
            working_by_emp_day[(ra.employee_id, ra.assignment_date)].append(ra)

    new_conflicts: list[RosterConflict] = []

    # 1. Validate every scheduled employee-day shift
    for (emp_id, d), shifts in working_by_emp_day.items():
        emp = emp_by_id.get(emp_id)
        if not emp:
            continue

        # Check approved leave / comp-off / weekly off / temp unavail
        non_work = _get_non_working_reason(
            emp, d, approved_leave_dates, hard_weekly_offs, comp_off_dates, temp_unavail_dates
        )
        if non_work:
            ctype_map = {
                "leave": "leave_conflict",
                "comp_off": "comp_off_conflict",
                "weekly_off": "weekly_off_conflict",
                "unavailable": "leave_conflict",
            }
            ctype = ctype_map.get(non_work, "leave_conflict")
            first_s = shifts[0]
            b_name = first_s.brand.name if first_s.brand else None
            p_code = first_s.process.code if first_s.process else None
            p_name = first_s.process.name if first_s.process else None
            new_conflicts.append(
                RosterConflict(
                    roster_run_id=run.id,
                    conflict_date=d,
                    brand_id=first_s.brand_id,
                    process_id=first_s.process_id,
                    brand_process_id=first_s.brand_process_id,
                    employee_id=emp.id,
                    conflict_type=ctype,
                    category="employee_conflict",
                    severity="critical",
                    blocks_publishing=True,
                    required_staff=1,
                    assigned_staff=0,
                    description=f"{emp.full_name} is scheduled as working on {d.isoformat()} despite {non_work.replace('_', ' ')}.",
                    ai_explanation=build_conflict_explanation(
                        ctype, b_name, p_name, p_code, d, 1, 0, emp.full_name
                    ),
                    suggested_resolution="Use 'Find Backup' to reassign shift or run Targeted Repair.",
                )
            )

        # Check process eligibility and overlapping distinct brands (>2 brands or >100% alloc)
        distinct_brands = {s.brand_id for s in shifts if s.brand_id is not None}
        if len(distinct_brands) > 1:
            # Check total allocation across distinct brands
            total_alloc = 0
            for b_id in distinct_brands:
                b_alloc = 100
                for s in shifts:
                    if s.brand_id == b_id and s.brand_process_id:
                        a = ctx["emp_bp_assignment"].get((emp_id, s.brand_process_id))
                        if a:
                            b_alloc = min(b_alloc, a.allocation_percentage)
                total_alloc += b_alloc
            if total_alloc > 100:
                new_conflicts.append(
                    RosterConflict(
                        roster_run_id=run.id,
                        conflict_date=d,
                        employee_id=emp.id,
                        conflict_type="overlapping_responsibility",
                        category="employee_conflict",
                        severity="critical",
                        blocks_publishing=True,
                        required_staff=1,
                        assigned_staff=1,
                        description=f"{emp.full_name} has overlapping cross-brand allocations ({total_alloc}%) on {d.isoformat()}.",
                        ai_explanation=build_conflict_explanation(
                            "overlapping_responsibility", None, None, None, d, 1, 1, emp.full_name
                        ),
                        suggested_resolution="Reassign one of the conflicting brand duties to a backup.",
                    )
                )

        for s in shifts:
            if s.process_id and s.process_id not in eligible_proc_map.get(emp.id, set()):
                new_conflicts.append(
                    RosterConflict(
                        roster_run_id=run.id,
                        conflict_date=d,
                        brand_id=s.brand_id,
                        process_id=s.process_id,
                        brand_process_id=s.brand_process_id,
                        employee_id=emp.id,
                        conflict_type="ineligible_assignment",
                        category="employee_conflict",
                        severity="critical",
                        blocks_publishing=True,
                        required_staff=1,
                        assigned_staff=0,
                        description=f"{emp.full_name} is assigned to ineligible process on {d.isoformat()}.",
                        ai_explanation=build_conflict_explanation(
                            "ineligible_assignment",
                            s.brand.name if s.brand else None,
                            s.process.name if s.process else None,
                            s.process.code if s.process else None,
                            d,
                            1,
                            0,
                            emp.full_name,
                        ),
                        suggested_resolution="Reassign to an eligible employee.",
                    )
                )

        pref_dow = WEEKDAY_MAP.get(emp.weekly_off_preference.lower(), 6)
        if d.weekday() == pref_dow and not non_work:
            new_conflicts.append(
                RosterConflict(
                    roster_run_id=run.id,
                    conflict_date=d,
                    employee_id=emp.id,
                    conflict_type="preference_violation",
                    category="preference_violation",
                    severity="low",
                    blocks_publishing=False,
                    required_staff=1,
                    assigned_staff=1,
                    description=f"{emp.full_name} scheduled on preferred weekly off ({emp.weekly_off_preference.title()}) on {d.isoformat()}.",
                    ai_explanation=build_conflict_explanation(
                        "preference_violation", None, None, None, d, 1, 1, emp.full_name
                    ),
                    suggested_resolution="Non-blocking preference notice.",
                )
            )

        if d in pending_leave_dates.get(emp.id, set()):
            new_conflicts.append(
                RosterConflict(
                    roster_run_id=run.id,
                    conflict_date=d,
                    employee_id=emp.id,
                    conflict_type="pending_leave_risk",
                    category="warning",
                    severity="medium",
                    blocks_publishing=False,
                    required_staff=1,
                    assigned_staff=1,
                    description=f"{emp.full_name} is scheduled on {d.isoformat()} with a pending leave request.",
                    ai_explanation=f"{emp.full_name} has a pending leave on {d.isoformat()}. Approving it will require backup coverage.",
                    suggested_resolution="Review pending leave and prepare backup.",
                )
            )

    # 2. Validate daily Brand-Process minimum staffing & single-resource warnings
    total_required_slots = 0
    total_covered_slots = 0
    gap_count = 0

    for bp in active_bps:
        if len(bp_all_assignments.get(bp.id, [])) == 1:
            only_a = bp_all_assignments[bp.id][0]
            new_conflicts.append(
                RosterConflict(
                    roster_run_id=run.id,
                    conflict_date=dates[0],
                    brand_id=bp.brand_id,
                    process_id=bp.process_id,
                    brand_process_id=bp.id,
                    employee_id=only_a.employee_id,
                    conflict_type="no_backup_available",
                    category="warning",
                    severity="medium",
                    blocks_publishing=False,
                    required_staff=bp.working_rule.min_staffing if bp.working_rule else 1,
                    assigned_staff=1,
                    description=f"{bp.brand.name} ({bp.process.code}) has 1 dedicated employee and 0 configured backups.",
                    ai_explanation=build_conflict_explanation(
                        "no_backup_available",
                        bp.brand.name,
                        bp.process.name,
                        bp.process.code,
                        dates[0],
                        1,
                        1,
                        emp_by_id[only_a.employee_id].full_name,
                    ),
                    suggested_resolution=f"Add a backup assignment in {bp.brand.pod.name if bp.brand.pod else 'company'} for {bp.process.code}.",
                )
            )

        rule = bp.working_rule
        for d in dates:
            if not _does_process_operate(rule, d, holiday_dates):
                continue
            min_req = _get_min_staffing(rule, d)
            total_required_slots += min_req
            shifts = working_by_bp_day.get((bp.id, d), [])
            # Only count valid active employees who are NOT blocked by approved leave/unavailability
            valid_working = 0
            for s in shifts:
                emp = emp_by_id.get(s.employee_id)
                if not emp:
                    continue
                if _get_non_working_reason(
                    emp, d, approved_leave_dates, hard_weekly_offs, comp_off_dates, temp_unavail_dates
                ):
                    continue
                if s.process_id and s.process_id not in eligible_proc_map.get(emp.id, set()):
                    continue
                valid_working += 1

            total_covered_slots += min(min_req, valid_working)
            if valid_working < min_req:
                gap_count += 1
                ctype = "no_available_employee" if valid_working == 0 else "understaffed"
                cat = "critical_conflict" if valid_working == 0 else "coverage_gap"
                sev = "critical" if valid_working == 0 else "high"
                new_conflicts.append(
                    RosterConflict(
                        roster_run_id=run.id,
                        conflict_date=d,
                        brand_id=bp.brand_id,
                        process_id=bp.process_id,
                        brand_process_id=bp.id,
                        conflict_type=ctype,
                        category=cat,
                        severity=sev,
                        blocks_publishing=True,
                        required_staff=min_req,
                        assigned_staff=valid_working,
                        description=f"{bp.brand.name} ({bp.process.code}) requires {min_req} staff on {d.isoformat()}, valid scheduled: {valid_working}.",
                        ai_explanation=build_conflict_explanation(
                            ctype,
                            bp.brand.name,
                            bp.process.name,
                            bp.process.code,
                            d,
                            min_req,
                            valid_working,
                            None,
                        ),
                        suggested_resolution=f"Click 'Find Backup' to assign an eligible employee from {bp.brand.pod.name if bp.brand.pod else 'pool'}.",
                    )
                )

    # Replace conflicts cleanly
    db.query(RosterConflict).filter(RosterConflict.roster_run_id == run.id).delete()
    db.add_all(new_conflicts)

    cov_pct = (
        round((total_covered_slots / total_required_slots) * 100, 2)
        if total_required_slots > 0
        else 100.0
    )
    blocking_cnt = sum(1 for c in new_conflicts if c.blocks_publishing)

    prev_state = f"status={run.status}, cov={run.coverage_percentage}%, gaps={run.gap_count}"
    run.total_required_slots = total_required_slots
    run.total_covered_slots = total_covered_slots
    run.coverage_percentage = cov_pct
    run.conflict_count = len(new_conflicts)
    run.gap_count = gap_count
    run.validated_at = datetime.now(timezone.utc)

    if blocking_cnt > 0 and run.status in ("validated", "pending_approval", "approved", "published"):
        if run.status == "published":
            create_notification(
                db,
                title=f"Published Roster Affected: {run.name}",
                message=f"Revalidation detected {blocking_cnt} blocking conflict(s). Roster moved back to 'generated' pending repair.",
                category="published_change",
                severity="critical",
                entity_type="roster_run",
                entity_id=run.id,
            )
        run.status = "generated"
    elif blocking_cnt == 0 and run.status in ("draft", "generated", "rejected"):
        run.status = "validated"

    record_audit(
        db,
        entity_type="roster_run",
        entity_id=run.id,
        action="revalidate",
        actor=actor,
        summary=f"Revalidated {run.name}: {cov_pct}% coverage, {gap_count} gaps, {blocking_cnt} blocking conflicts",
        previous_value=prev_state,
        new_value=f"status={run.status}, cov={cov_pct}%, gaps={gap_count}",
        reason=reason,
    )
    db.commit()
    db.refresh(run)
    return run


def recommend_backups(
    db: Session,
    roster_run_id: int,
    target_date: date,
    brand_process_id: int,
) -> list[dict[str, Any]]:
    run = (
        db.query(RosterRun)
        .options(joinedload(RosterRun.assignments).joinedload(RosterAssignment.brand))
        .filter(RosterRun.id == roster_run_id)
        .first()
    )
    if not run:
        raise ValueError("Roster run not found")

    bp = (
        db.query(BrandProcess)
        .options(joinedload(BrandProcess.brand).joinedload(Brand.pod), joinedload(BrandProcess.process))
        .filter(BrandProcess.id == brand_process_id)
        .first()
    )
    if not bp:
        raise ValueError("Brand-process not found")

    ctx = _load_scheduling_context(db, run.month, run.year, "company", None)
    employees: list[Employee] = ctx["all_active_employees"]
    eligible_proc_map = ctx["eligible_proc_map"]
    approved_leave_dates = ctx["approved_leave_dates"]
    hard_weekly_offs = ctx["hard_weekly_offs"]
    comp_off_dates = ctx["comp_off_dates"]
    temp_unavail_dates = ctx["temp_unavail_dates"]

    # Calculate current roster load per employee
    monthly_days: dict[int, set[date]] = defaultdict(set)
    on_date_brands: dict[int, list[str]] = defaultdict(list)
    already_on_bp_today: set[int] = set()
    for ra in run.assignments:
        if ra.shift_status == "working":
            monthly_days[ra.employee_id].add(ra.assignment_date)
            if ra.assignment_date == target_date:
                if ra.brand_id and ra.brand:
                    on_date_brands[ra.employee_id].append(ra.brand.name)
                if ra.brand_process_id == brand_process_id:
                    already_on_bp_today.add(ra.employee_id)

    week_start = target_date - timedelta(days=3)
    week_end = target_date + timedelta(days=3)

    assigned_brand_emps = {
        a.employee_id
        for a in db.query(Assignment)
        .filter(Assignment.brand_id == bp.brand_id, Assignment.is_active.is_(True))
        .all()
    }

    candidates = []
    for emp in employees:
        if emp.id in already_on_bp_today:
            continue
        if bp.process_id not in eligible_proc_map.get(emp.id, set()):
            continue

        non_work = _get_non_working_reason(
            emp, target_date, approved_leave_dates, hard_weekly_offs, comp_off_dates, temp_unavail_dates
        )
        is_avail = non_work is None
        m_days = len(monthly_days[emp.id])
        w_days = sum(1 for d in monthly_days[emp.id] if week_start <= d <= week_end)
        max_w_days = max(1, min(7, emp.workload_limit // 8))
        existing_brands = sorted(set(on_date_brands[emp.id]))
        same_pod = emp.pod_id == bp.brand.pod_id if bp.brand else False
        brand_affinity = emp.id in assigned_brand_emps

        would_conflict = False
        reasons = [f"Eligible for {bp.process.code}"]
        if same_pod:
            reasons.append(f"Same pod ({bp.brand.pod.name})")
        if brand_affinity:
            reasons.append(f"Already familiar with {bp.brand.name}")

        if not is_avail:
            would_conflict = True
            reasons.append(f"Unavailable ({non_work.replace('_', ' ')})")
            impact = f"Blocked: {emp.full_name} has {non_work.replace('_', ' ')} on {target_date.isoformat()}."
        elif existing_brands and bp.brand.name not in existing_brands:
            if len(existing_brands) >= 1:
                would_conflict = True
                reasons.append(f"Already assigned to {', '.join(existing_brands)}")
                impact = f"Cross-brand warning: {emp.full_name} is already working {', '.join(existing_brands)} on {target_date.isoformat()}."
            else:
                impact = "No conflict."
        elif w_days >= max_w_days:
            would_conflict = True
            reasons.append(f"At weekly cap ({w_days}/{max_w_days} days)")
            impact = f"Workload warning: {emp.full_name} reaches weekly limit ({w_days}/{max_w_days} days)."
        else:
            reasons.append(f"Free on {target_date.isoformat()} ({m_days} working days this month)")
            impact = f"Safe to assign: Zero conflicts on {target_date.isoformat()} ({w_days}/{max_w_days} weekly days)."

        score = 100
        if not is_avail:
            score -= 80
        if would_conflict:
            score -= 40
        if same_pod:
            score += 20
        if brand_affinity:
            score += 15
        if not existing_brands:
            score += 15
        score -= m_days  # Favor lower monthly workload

        candidates.append(
            {
                "employee_id": emp.id,
                "employee_code": emp.employee_code,
                "employee_name": emp.full_name,
                "pod_id": emp.pod_id,
                "pod_name": emp.pod.name if emp.pod else None,
                "same_pod": same_pod,
                "already_assigned_to_brand": brand_affinity,
                "score": max(0, score),
                "is_available": is_avail,
                "would_cause_conflict": would_conflict,
                "existing_brands_on_date": existing_brands,
                "monthly_working_days": m_days,
                "weekly_working_days": w_days,
                "max_weekly_days": max_w_days,
                "reasons": reasons,
                "impact_summary": impact,
            }
        )

    candidates.sort(key=lambda c: (-int(c["is_available"]), int(c["would_cause_conflict"]), -c["score"], c["monthly_working_days"]))
    return candidates[:10]


def apply_backup_recommendation(
    db: Session,
    roster_run_id: int,
    assignment_date: date,
    brand_process_id: int,
    employee_id: int,
    replace_assignment_id: int | None = None,
    reason: str = "Manager-confirmed backup allocation",
    actor: str = "Operations Manager",
) -> RosterRun:
    run = db.query(RosterRun).filter(RosterRun.id == roster_run_id).first()
    if not run:
        raise ValueError("Roster run not found")

    bp = (
        db.query(BrandProcess)
        .options(joinedload(BrandProcess.brand), joinedload(BrandProcess.process), joinedload(BrandProcess.working_rule))
        .filter(BrandProcess.id == brand_process_id)
        .first()
    )
    emp = (
        db.query(Employee)
        .options(joinedload(Employee.eligible_processes))
        .filter(Employee.id == employee_id)
        .first()
    )
    if not bp or not emp:
        raise ValueError("Brand-process or employee not found")

    if bp.process_id not in {p.id for p in emp.eligible_processes}:
        raise ValueError(f"{emp.full_name} is not eligible for process {bp.process.code}")

    # Check approved leave
    approved_leave = (
        db.query(Leave)
        .filter(
            Leave.employee_id == employee_id,
            Leave.status == "approved",
            Leave.start_date <= assignment_date,
            Leave.end_date >= assignment_date,
        )
        .first()
    )
    if approved_leave:
        raise ValueError(f"{emp.full_name} has approved leave on {assignment_date.isoformat()}")

    hrs = bp.working_rule.required_working_hours if bp.working_rule else 8.0
    prev_val = "Unassigned / Coverage Gap"

    if replace_assignment_id:
        old = db.query(RosterAssignment).filter(RosterAssignment.id == replace_assignment_id).first()
        if old:
            prev_val = f"Emp#{old.employee_id} ({old.shift_status})"
            db.delete(old)
    else:
        # Clear any invalid working shift for this exact (date, brand_process_id) belonging to an unavailable employee
        ctx = _load_scheduling_context(db, run.month, run.year, run.scope_type, run.pod_id)
        existing_on_slot = (
            db.query(RosterAssignment)
            .filter(
                RosterAssignment.roster_run_id == run.id,
                RosterAssignment.assignment_date == assignment_date,
                RosterAssignment.brand_process_id == brand_process_id,
                RosterAssignment.shift_status == "working",
            )
            .all()
        )
        for slot_ra in existing_on_slot:
            slot_emp = ctx["emp_by_id"].get(slot_ra.employee_id)
            if slot_emp:
                non_w = _get_non_working_reason(
                    slot_emp,
                    assignment_date,
                    ctx["approved_leave_dates"],
                    ctx["hard_weekly_offs"],
                    ctx["comp_off_dates"],
                    ctx["temp_unavail_dates"],
                )
                if non_w:
                    prev_val = f"{slot_emp.full_name} ({non_w})"
                    slot_ra.shift_status = non_w
                    slot_ra.brand_id = None
                    slot_ra.process_id = None
                    slot_ra.brand_process_id = None
                    slot_ra.hours = 0.0
                    slot_ra.is_manual_override = True
                    slot_ra.notes = f"Replaced by backup {emp.full_name}"

    # Remove non-working placeholder row for this employee on that date so working row is clean
    db.query(RosterAssignment).filter(
        RosterAssignment.roster_run_id == run.id,
        RosterAssignment.employee_id == employee_id,
        RosterAssignment.assignment_date == assignment_date,
        RosterAssignment.shift_status != "working",
    ).delete()

    existing_same = (
        db.query(RosterAssignment)
        .filter(
            RosterAssignment.roster_run_id == run.id,
            RosterAssignment.employee_id == employee_id,
            RosterAssignment.assignment_date == assignment_date,
            RosterAssignment.brand_process_id == brand_process_id,
        )
        .first()
    )
    if not existing_same:
        db.add(
            RosterAssignment(
                roster_run_id=run.id,
                assignment_date=assignment_date,
                employee_id=employee_id,
                brand_id=bp.brand_id,
                process_id=bp.process_id,
                brand_process_id=bp.id,
                shift_status="working",
                hours=hrs,
                is_manual_override=True,
                notes=f"Backup applied: {reason}",
            )
        )

    record_audit(
        db,
        entity_type="roster_assignment",
        entity_id=run.id,
        action="apply_backup",
        actor=actor,
        summary=f"Assigned backup {emp.full_name} to {bp.brand.name} ({bp.process.code}) on {assignment_date.isoformat()}",
        previous_value=prev_val,
        new_value=f"{emp.full_name} ({bp.brand.name} - {bp.process.code})",
        reason=reason,
    )
    create_notification(
        db,
        title="Backup Coverage Applied",
        message=f"{emp.full_name} assigned to {bp.brand.name} ({bp.process.code}) on {assignment_date.isoformat()}.",
        category="roster",
        severity="success",
        entity_type="roster_run",
        entity_id=run.id,
    )
    db.commit()
    return revalidate_roster(db, run.id, actor=actor, reason=f"Post-backup revalidation: {reason}")


def repair_roster(
    db: Session,
    roster_run_id: int,
    actor: str = "Operations Manager",
) -> RosterRun:
    """Targeted repair: removes invalid working shifts (e.g. newly approved leave) and fills coverage gaps without altering valid shifts."""
    run = (
        db.query(RosterRun)
        .options(joinedload(RosterRun.assignments))
        .filter(RosterRun.id == roster_run_id)
        .first()
    )
    if not run:
        raise ValueError("Roster run not found")

    ctx = _load_scheduling_context(db, run.month, run.year, run.scope_type, run.pod_id)
    dates = ctx["dates"]
    active_bps = ctx["active_bps"]
    emp_by_id = ctx["emp_by_id"]
    approved_leave_dates = ctx["approved_leave_dates"]
    hard_weekly_offs = ctx["hard_weekly_offs"]
    comp_off_dates = ctx["comp_off_dates"]
    temp_unavail_dates = ctx["temp_unavail_dates"]
    holiday_dates = ctx["holiday_dates"]

    # 1. Remove shifts where employee is now blocked by leave/unavailability/off
    removed_count = 0
    for ra in list(run.assignments):
        if ra.shift_status == "working":
            emp = emp_by_id.get(ra.employee_id)
            if not emp:
                continue
            reason = _get_non_working_reason(
                emp,
                ra.assignment_date,
                approved_leave_dates,
                hard_weekly_offs,
                comp_off_dates,
                temp_unavail_dates,
            )
            if reason:
                ra.shift_status = reason
                ra.brand_id = None
                ra.process_id = None
                ra.brand_process_id = None
                ra.hours = 0.0
                ra.is_manual_override = True
                ra.notes = f"Cleared during targeted repair ({reason})"
                removed_count += 1

    db.flush()
    db.expire(run, ["assignments"])

    # 2. Fill uncovered operating slots using available eligible backups
    filled_count = 0
    for bp in active_bps:
        rule = bp.working_rule
        hrs = rule.required_working_hours if rule else 8.0
        for d in dates:
            if not _does_process_operate(rule, d, holiday_dates):
                continue
            min_req = _get_min_staffing(rule, d)
            cur_working = (
                db.query(RosterAssignment)
                .filter(
                    RosterAssignment.roster_run_id == run.id,
                    RosterAssignment.assignment_date == d,
                    RosterAssignment.brand_process_id == bp.id,
                    RosterAssignment.shift_status == "working",
                )
                .count()
            )
            if cur_working < min_req:
                candidates = recommend_backups(db, run.id, d, bp.id)
                for cand in candidates:
                    if cur_working >= min_req:
                        break
                    if cand["is_available"] and not cand["would_cause_conflict"]:
                        db.query(RosterAssignment).filter(
                            RosterAssignment.roster_run_id == run.id,
                            RosterAssignment.employee_id == cand["employee_id"],
                            RosterAssignment.assignment_date == d,
                            RosterAssignment.shift_status != "working",
                        ).delete()
                        db.add(
                            RosterAssignment(
                                roster_run_id=run.id,
                                assignment_date=d,
                                employee_id=cand["employee_id"],
                                brand_id=bp.brand_id,
                                process_id=bp.process_id,
                                brand_process_id=bp.id,
                                shift_status="working",
                                hours=hrs,
                                is_manual_override=True,
                                notes="Targeted repair backup fill",
                            )
                        )
                        db.flush()
                        db.expire(run, ["assignments"])
                        cur_working += 1
                        filled_count += 1

    record_audit(
        db,
        entity_type="roster_run",
        entity_id=run.id,
        action="targeted_repair",
        actor=actor,
        summary=f"Targeted repair on {run.name}: cleared {removed_count} invalid shift(s), filled {filled_count} gap slot(s)",
    )
    db.commit()
    return revalidate_roster(db, run.id, actor=actor, reason="Post-repair revalidation")
