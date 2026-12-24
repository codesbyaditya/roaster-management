import calendar
import json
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
from app.utils.audit import record_audit
from app.utils.notifications import create_notification

try:
    from ortools.sat.python import cp_model  # type: ignore

    ORTOOLS_AVAILABLE = True
except (ImportError, OSError):
    cp_model = None
    ORTOOLS_AVAILABLE = False

WEEKDAY_MAP = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

STRATEGY_METADATA = {
    "max_coverage": {
        "label": "Plan A: Maximum Coverage Priority",
        "description": "Prioritizes 100% client coverage first, utilizing backup staff and overriding soft preferences when needed.",
    },
    "weekly_off_fairness": {
        "label": "Plan B: Weekly-Off Distribution",
        "description": "Minimizes variance in weekly offs and Sunday shifts across employees while satisfying hard coverage rules.",
    },
    "balanced_preferences": {
        "label": "Plan C: Balanced Workload & Preferences",
        "description": "Balances monthly working days, consecutive-day streaks, and employee weekly-off preferences.",
    },
}


def _does_process_operate(rule, target_date: date, holiday_dates: set[date]) -> bool:
    if rule is None:
        return True
    weekday = target_date.weekday()
    weekday_flags = [
        rule.works_mon,
        rule.works_tue,
        rule.works_wed,
        rule.works_thu,
        rule.works_fri,
        rule.works_sat,
        rule.works_sun,
    ]
    if not weekday_flags[weekday]:
        return False
    if weekday == 6 and rule.sunday_policy == "off":
        return False
    if target_date in holiday_dates and rule.public_holiday_policy == "off":
        return False
    return True


def _get_min_staffing(rule, target_date: date) -> int:
    if rule is None:
        return 1
    if rule.weekday_staffing_overrides:
        try:
            overrides = json.loads(rule.weekday_staffing_overrides)
            key = str(target_date.weekday())
            if isinstance(overrides, dict) and key in overrides:
                return max(1, int(overrides[key]))
        except (ValueError, TypeError):
            pass
    if target_date.weekday() == 6 and rule.sunday_policy == "reduced" and rule.sunday_min_staffing:
        return max(1, int(rule.sunday_min_staffing))
    return max(1, int(rule.min_staffing))


def _get_non_working_reason(
    emp: Employee,
    target_date: date,
    approved_leave_dates: dict[int, dict[date, str]],
    hard_weekly_offs: dict[int, set[int]],
    comp_off_dates: dict[int, set[date]],
    temp_unavail_dates: dict[int, set[date]],
) -> str | None:
    if target_date in approved_leave_dates.get(emp.id, {}):
        ltype = approved_leave_dates[emp.id][target_date]
        return "comp_off" if ltype == "comp_off" else "leave"
    if target_date in comp_off_dates.get(emp.id, set()):
        return "comp_off"
    if target_date in temp_unavail_dates.get(emp.id, set()):
        return "unavailable"
    if target_date.weekday() in hard_weekly_offs.get(emp.id, set()):
        return "weekly_off"
    return None


def build_conflict_explanation(
    conflict_type: str,
    brand_name: str | None,
    process_name: str | None,
    process_code: str | None,
    conflict_date: date,
    required_staff: int,
    assigned_staff: int,
    employee_name: str | None,
    unavailable_reasons: list[str] | None = None,
) -> str:
    b_label = brand_name or "the brand"
    p_label = f"{process_name} ({process_code})" if process_name and process_code else (process_code or "the process")
    d_str = conflict_date.strftime("%b %d, %Y")

    if conflict_type in ("no_available_employee", "understaffed", "coverage_gap"):
        why = (
            f" Unavailable assigned staff: {', '.join(unavailable_reasons)}."
            if unavailable_reasons
            else ""
        )
        return (
            f"{p_label} for {b_label} requires {required_staff} employee(s) on {d_str}, "
            f"but only {assigned_staff} eligible employee(s) are scheduled.{why} "
            f"Use 'Find Backup' to assign an eligible candidate or update the pod's backup roster."
        )
    if conflict_type == "leave_conflict":
        return (
            f"{employee_name or 'An assigned employee'} has an approved leave on {d_str}, "
            f"which blocks scheduling on {b_label} ({p_label}). Reassign this shift to an eligible backup or run targeted repair."
        )
    if conflict_type == "weekly_off_conflict":
        return (
            f"{employee_name or 'An employee'} is scheduled on {d_str}, which conflicts with their configured weekly off. "
            f"Move them to Weekly Off and assign a backup employee."
        )
    if conflict_type == "comp_off_conflict":
        return (
            f"{employee_name or 'An employee'} has a registered comp-off on {d_str} and cannot be scheduled for {b_label} ({p_label})."
        )
    if conflict_type == "overlapping_responsibility":
        return (
            f"{employee_name or 'An employee'} exceeds 100% daily cross-brand allocation on {d_str}, creating overlapping incompatible responsibilities."
        )
    if conflict_type == "ineligible_assignment":
        return (
            f"{employee_name or 'An employee'} is assigned to {b_label} ({p_label}) without having {process_code or 'this process'} in their eligible processes."
        )
    if conflict_type == "no_backup_available":
        return (
            f"{b_label} ({p_label}) relies on a single assigned employee with no designated backup. "
            f"Any leave or weekly off will immediately create a coverage gap."
        )
    if conflict_type == "preference_violation":
        return (
            f"{employee_name or 'An employee'} was scheduled on their preferred weekly-off day or above consecutive-day target on {d_str} to preserve coverage."
        )
    if conflict_type == "working_rule_change_impact":
        return (
            f"Operating calendar or minimum staffing rules for {b_label} ({p_label}) changed after this roster was generated. Revalidate or repair affected dates."
        )
    return (
        f"Scheduling conflict on {d_str} for {b_label} ({p_label}): {assigned_staff} of {required_staff} required staff assigned."
    )


def _load_scheduling_context(
    db: Session, month: int, year: int, scope_type: str, pod_id: int | None
) -> dict[str, Any]:
    num_days = calendar.monthrange(year, month)[1]
    dates = [date(year, month, d) for d in range(1, num_days + 1)]
    month_start, month_end = dates[0], dates[-1]

    holidays = (
        db.query(PublicHoliday)
        .filter(
            PublicHoliday.is_active.is_(True),
            PublicHoliday.holiday_date >= month_start,
            PublicHoliday.holiday_date <= month_end,
        )
        .all()
    )
    holiday_dates = {h.holiday_date for h in holidays}
    holiday_names = {h.holiday_date: h.name for h in holidays}

    brand_query = (
        db.query(Brand)
        .options(
            joinedload(Brand.pod),
            joinedload(Brand.brand_processes).joinedload(BrandProcess.working_rule),
            joinedload(Brand.brand_processes).joinedload(BrandProcess.process),
        )
        .filter(Brand.operational_status == "active")
    )
    if scope_type == "pod" and pod_id is not None:
        brand_query = brand_query.filter(Brand.pod_id == pod_id)
    brands = brand_query.order_by(Brand.name).all()

    active_bps: list[BrandProcess] = []
    for b in brands:
        for bp in b.brand_processes:
            if bp.is_active and bp.process and bp.process.is_active:
                active_bps.append(bp)

    all_active_employees = (
        db.query(Employee)
        .options(joinedload(Employee.eligible_processes), joinedload(Employee.pod))
        .filter(Employee.employment_status == "active")
        .order_by(Employee.employee_code)
        .all()
    )
    emp_by_id = {e.id: e for e in all_active_employees}
    eligible_proc_map = {e.id: {p.id for p in e.eligible_processes} for e in all_active_employees}

    bp_ids = {bp.id for bp in active_bps}
    assignments = (
        db.query(Assignment)
        .filter(Assignment.is_active.is_(True), Assignment.brand_process_id.in_(bp_ids))
        .all()
        if bp_ids
        else []
    )

    if scope_type == "pod" and pod_id is not None:
        assigned_emp_ids = {a.employee_id for a in assignments}
        employees = [
            e for e in all_active_employees if e.pod_id == pod_id or e.id in assigned_emp_ids
        ]
    else:
        employees = all_active_employees

    leaves = (
        db.query(Leave)
        .filter(
            Leave.status.in_(["approved", "pending"]),
            Leave.start_date <= month_end,
            Leave.end_date >= month_start,
        )
        .all()
    )
    approved_leave_dates: dict[int, dict[date, str]] = defaultdict(dict)
    pending_leave_dates: dict[int, set[date]] = defaultdict(set)
    for lv in leaves:
        cur = max(lv.start_date, month_start)
        end = min(lv.end_date, month_end)
        while cur <= end:
            if lv.status == "approved":
                approved_leave_dates[lv.employee_id][cur] = lv.leave_type
            elif lv.status == "pending":
                pending_leave_dates[lv.employee_id].add(cur)
            cur += timedelta(days=1)

    avail_entries = (
        db.query(EmployeeAvailability).filter(EmployeeAvailability.is_active.is_(True)).all()
    )
    hard_weekly_offs: dict[int, set[int]] = defaultdict(set)
    comp_off_dates: dict[int, set[date]] = defaultdict(set)
    temp_unavail_dates: dict[int, set[date]] = defaultdict(set)
    for av in avail_entries:
        if av.entry_type == "weekly_off" and av.day_of_week is not None and not av.is_available:
            hard_weekly_offs[av.employee_id].add(av.day_of_week)
        elif av.entry_type == "comp_off" and av.specific_date is not None and not av.is_available:
            comp_off_dates[av.employee_id].add(av.specific_date)
        elif (
            av.entry_type == "temporary_unavailability"
            and av.specific_date is not None
            and not av.is_available
        ):
            temp_unavail_dates[av.employee_id].add(av.specific_date)

    bp_valid_assignments: dict[tuple[int, date], list[Assignment]] = defaultdict(list)
    bp_all_assignments: dict[int, list[Assignment]] = defaultdict(list)
    emp_bp_assignment: dict[tuple[int, int], Assignment] = {}
    eligibility_mismatches: list[tuple[Assignment, Employee, BrandProcess]] = []
    bp_by_id = {bp.id: bp for bp in active_bps}

    for a in assignments:
        emp = emp_by_id.get(a.employee_id)
        bp = bp_by_id.get(a.brand_process_id)
        if not emp or not bp:
            continue
        if bp.process_id not in eligible_proc_map.get(emp.id, set()):
            eligibility_mismatches.append((a, emp, bp))
            continue
        bp_all_assignments[bp.id].append(a)
        emp_bp_assignment[(emp.id, bp.id)] = a
        for d in dates:
            if a.effective_from and d < a.effective_from:
                continue
            if a.effective_to and d > a.effective_to:
                continue
            if _does_process_operate(bp.working_rule, d, holiday_dates):
                bp_valid_assignments[(bp.id, d)].append(a)

    return {
        "dates": dates,
        "month_start": month_start,
        "month_end": month_end,
        "holiday_dates": holiday_dates,
        "holiday_names": holiday_names,
        "brands": brands,
        "active_bps": active_bps,
        "bp_by_id": bp_by_id,
        "employees": employees,
        "all_active_employees": all_active_employees,
        "emp_by_id": emp_by_id,
        "eligible_proc_map": eligible_proc_map,
        "approved_leave_dates": approved_leave_dates,
        "pending_leave_dates": pending_leave_dates,
        "hard_weekly_offs": hard_weekly_offs,
        "comp_off_dates": comp_off_dates,
        "temp_unavail_dates": temp_unavail_dates,
        "bp_valid_assignments": bp_valid_assignments,
        "bp_all_assignments": bp_all_assignments,
        "emp_bp_assignment": emp_bp_assignment,
        "eligibility_mismatches": eligibility_mismatches,
    }


def _solve_deterministic(
    ctx: dict[str, Any],
    strategy: str = "max_coverage",
) -> tuple[dict[tuple[int, int], bool], dict[tuple[int, int, int], bool]]:
    dates: list[date] = ctx["dates"]
    employees: list[Employee] = ctx["employees"]
    active_bps: list[BrandProcess] = ctx["active_bps"]
    bp_valid_assignments = ctx["bp_valid_assignments"]
    approved_leave_dates = ctx["approved_leave_dates"]
    hard_weekly_offs = ctx["hard_weekly_offs"]
    comp_off_dates = ctx["comp_off_dates"]
    temp_unavail_dates = ctx["temp_unavail_dates"]
    holiday_dates = ctx["holiday_dates"]
    emp_by_id = ctx["emp_by_id"]

    worked_map: dict[tuple[int, int], bool] = defaultdict(bool)
    assign_map: dict[tuple[int, int, int], bool] = defaultdict(bool)
    worked_days_count: dict[int, int] = defaultdict(int)
    sunday_worked_count: dict[int, int] = defaultdict(int)
    daily_brand_alloc: dict[tuple[int, int], dict[int, int]] = defaultdict(dict)

    role_rank = {"primary": 0, "shared": 1, "backup": 2}

    def _rolling_week_days(emp_id: int, d_idx: int) -> int:
        start = max(0, d_idx - 6)
        return sum(1 for i in range(start, d_idx + 1) if worked_map[(emp_id, i)])

    def _consecutive_streak_before(emp_id: int, d_idx: int) -> int:
        streak = 0
        i = d_idx - 1
        while i >= 0 and worked_map[(emp_id, i)]:
            streak += 1
            i -= 1
        return streak

    def _can_take_assignment(emp: Employee, a: Assignment, d_idx: int, d: date) -> bool:
        if _get_non_working_reason(
            emp, d, approved_leave_dates, hard_weekly_offs, comp_off_dates, temp_unavail_dates
        ):
            return False

        max_days_week = max(1, min(7, emp.workload_limit // 8))
        if not worked_map[(emp.id, d_idx)]:
            if _rolling_week_days(emp.id, d_idx) + 1 > max_days_week:
                return False

        cur_brands = daily_brand_alloc[(emp.id, d_idx)]
        if a.brand_id not in cur_brands:
            if sum(cur_brands.values()) + a.allocation_percentage > 100:
                return False
        return True

    for d_idx, d in enumerate(dates):
        operating_bps = [
            bp for bp in active_bps if _does_process_operate(bp.working_rule, d, holiday_dates)
        ]
        operating_bps.sort(
            key=lambda bp: (
                len(
                    [
                        a
                        for a in bp_valid_assignments.get((bp.id, d), [])
                        if _get_non_working_reason(
                            emp_by_id[a.employee_id],
                            d,
                            approved_leave_dates,
                            hard_weekly_offs,
                            comp_off_dates,
                            temp_unavail_dates,
                        )
                        is None
                    ]
                ),
                -_get_min_staffing(bp.working_rule, d),
                bp.brand_id,
                bp.process_id,
            )
        )

        for bp in operating_bps:
            rule = bp.working_rule
            min_req = _get_min_staffing(rule, d)
            valid_list = bp_valid_assignments.get((bp.id, d), [])

            candidates: list[tuple[tuple, Assignment, Employee]] = []
            for a in valid_list:
                emp = emp_by_id.get(a.employee_id)
                if not emp or not _can_take_assignment(emp, a, d_idx, d):
                    continue
                already_on_brand = 0 if a.brand_id in daily_brand_alloc[(emp.id, d_idx)] else 1
                pref_dow = WEEKDAY_MAP.get(emp.weekly_off_preference.lower(), 6)
                pref_penalty = 1 if d.weekday() == pref_dow else 0
                streak_penalty = (
                    1 if _consecutive_streak_before(emp.id, d_idx) >= emp.max_consecutive_days else 0
                )
                r_rank = role_rank.get(a.assignment_role, 3)

                if strategy == "weekly_off_fairness":
                    score = (
                        already_on_brand,
                        sunday_worked_count[emp.id] if d.weekday() == 6 else 0,
                        streak_penalty,
                        worked_days_count[emp.id],
                        pref_penalty,
                        r_rank,
                        emp.id,
                    )
                elif strategy == "balanced_preferences":
                    score = (
                        already_on_brand,
                        pref_penalty,
                        streak_penalty,
                        worked_days_count[emp.id],
                        r_rank,
                        emp.id,
                    )
                else:
                    # max_coverage: primary owners first, pack same-brand duties cleanly
                    score = (
                        already_on_brand,
                        r_rank,
                        pref_penalty,
                        streak_penalty,
                        worked_days_count[emp.id],
                        emp.id,
                    )
                candidates.append((score, a, emp))

            candidates.sort(key=lambda item: item[0])
            assigned_here = 0
            for _score, a, emp in candidates:
                if assigned_here >= min_req:
                    break
                assign_map[(emp.id, bp.id, d_idx)] = True
                if not worked_map[(emp.id, d_idx)]:
                    worked_map[(emp.id, d_idx)] = True
                    worked_days_count[emp.id] += 1
                    if d.weekday() == 6:
                        sunday_worked_count[emp.id] += 1
                cur_alloc = daily_brand_alloc[(emp.id, d_idx)].get(a.brand_id, 0)
                daily_brand_alloc[(emp.id, d_idx)][a.brand_id] = max(
                    cur_alloc, a.allocation_percentage
                )
                assigned_here += 1

    return worked_map, assign_map


def _solve_with_ortools(ctx: dict[str, Any], strategy: str = "max_coverage"):
    dates: list[date] = ctx["dates"]
    employees: list[Employee] = ctx["employees"]
    active_bps: list[BrandProcess] = ctx["active_bps"]
    bp_valid_assignments = ctx["bp_valid_assignments"]
    emp_bp_assignment = ctx["emp_bp_assignment"]
    approved_leave_dates = ctx["approved_leave_dates"]
    hard_weekly_offs = ctx["hard_weekly_offs"]
    comp_off_dates = ctx["comp_off_dates"]
    temp_unavail_dates = ctx["temp_unavail_dates"]
    holiday_dates = ctx["holiday_dates"]

    num_days = len(dates)
    model = cp_model.CpModel()
    W = {}
    for emp in employees:
        for d_idx, d in enumerate(dates):
            non_work = _get_non_working_reason(
                emp, d, approved_leave_dates, hard_weekly_offs, comp_off_dates, temp_unavail_dates
            )
            var = model.NewBoolVar(f"w_{emp.id}_{d_idx}")
            if non_work is not None:
                model.Add(var == 0)
            W[(emp.id, d_idx)] = var

    x = {}
    emp_day_bps: dict[tuple[int, int], list[tuple[int, Assignment]]] = defaultdict(list)
    for (bp_id, d), valid_list in bp_valid_assignments.items():
        d_idx = d.day - 1
        for a in valid_list:
            var = model.NewBoolVar(f"x_{a.employee_id}_{bp_id}_{d_idx}")
            x[(a.employee_id, bp_id, d_idx)] = var
            model.Add(var <= W[(a.employee_id, d_idx)])
            emp_day_bps[(a.employee_id, d_idx)].append((bp_id, a))

    for emp in employees:
        for d_idx in range(num_days):
            items = emp_day_bps.get((emp.id, d_idx), [])
            if not items:
                model.Add(W[(emp.id, d_idx)] == 0)
            else:
                model.Add(W[(emp.id, d_idx)] <= sum(x[(emp.id, bp_id, d_idx)] for bp_id, _ in items))

    for emp in employees:
        max_days_week = max(1, min(7, emp.workload_limit // 8))
        for d_idx in range(num_days):
            items = emp_day_bps.get((emp.id, d_idx), [])
            if not items:
                continue
            by_brand: dict[int, list[tuple[int, Assignment]]] = defaultdict(list)
            for bp_id, a in items:
                by_brand[a.brand_id].append((bp_id, a))
            if len(by_brand) > 1:
                brand_active_vars = []
                brand_weights = []
                for b_id, b_items in by_brand.items():
                    b_var = model.NewBoolVar(f"bact_{emp.id}_{b_id}_{d_idx}")
                    for bp_id, _ in b_items:
                        model.Add(x[(emp.id, bp_id, d_idx)] <= b_var)
                    model.Add(b_var <= sum(x[(emp.id, bp_id, d_idx)] for bp_id, _ in b_items))
                    brand_active_vars.append(b_var)
                    brand_weights.append(max(a.allocation_percentage for _, a in b_items))
                model.Add(sum(w * v for w, v in zip(brand_weights, brand_active_vars)) <= 100)

        for start_idx in range(max(1, num_days - 6)):
            window = range(start_idx, min(num_days, start_idx + 7))
            model.Add(sum(W[(emp.id, idx)] for idx in window) <= max_days_week)

    penalty_terms = []
    for bp in active_bps:
        rule = bp.working_rule
        for d_idx, d in enumerate(dates):
            if not _does_process_operate(rule, d, holiday_dates):
                continue
            min_req = _get_min_staffing(rule, d)
            max_req = max(min_req, rule.max_staffing if rule else 2)
            valid_list = bp_valid_assignments.get((bp.id, d), [])
            assigned_vars = [x[(a.employee_id, bp.id, d_idx)] for a in valid_list]
            sf = model.NewIntVar(0, min_req, f"sf_{bp.id}_{d_idx}")
            if assigned_vars:
                model.Add(sum(assigned_vars) + sf >= min_req)
                model.Add(sum(assigned_vars) <= max_req)
            else:
                model.Add(sf == min_req)
            penalty_terms.append(100_000 * sf)

    pref_weight = 400 if strategy == "balanced_preferences" else 150
    spread_weight = 120 if strategy == "weekly_off_fairness" else 25
    backup_weight = 100 if strategy == "weekly_off_fairness" else 200

    total_worked_vars = []
    for emp in employees:
        pref_dow = WEEKDAY_MAP.get(emp.weekly_off_preference.lower(), 6)
        emp_total = model.NewIntVar(0, num_days, f"tot_{emp.id}")
        model.Add(emp_total == sum(W[(emp.id, d_idx)] for d_idx in range(num_days)))
        total_worked_vars.append(emp_total)
        for d_idx, d in enumerate(dates):
            if d.weekday() == pref_dow:
                penalty_terms.append(pref_weight * W[(emp.id, d_idx)])
        consec_limit = max(1, min(14, emp.max_consecutive_days))
        if num_days > consec_limit:
            for start_idx in range(num_days - consec_limit):
                window = range(start_idx, start_idx + consec_limit + 1)
                excess = model.NewBoolVar(f"consec_{emp.id}_{start_idx}")
                model.Add(sum(W[(emp.id, idx)] for idx in window) <= consec_limit + excess)
                penalty_terms.append(500 * excess)

    for (emp_id, bp_id, _d_idx), var in x.items():
        a = emp_bp_assignment[(emp_id, bp_id)]
        if a.assignment_role == "backup":
            penalty_terms.append(backup_weight * var)
        elif a.assignment_role == "shared":
            penalty_terms.append(20 * var)

    if len(total_worked_vars) > 1:
        max_worked = model.NewIntVar(0, num_days, "max_worked")
        min_worked = model.NewIntVar(0, num_days, "min_worked")
        for tv in total_worked_vars:
            model.Add(tv <= max_worked)
            model.Add(tv >= min_worked)
        spread = model.NewIntVar(0, num_days, "spread")
        model.Add(spread == max_worked - min_worked)
        penalty_terms.append(spread_weight * spread)

    if penalty_terms:
        model.Minimize(sum(penalty_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 10.0
    solver.parameters.num_search_workers = 4
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"OR-Tools solver returned {solver.StatusName(status)}")

    return (
        {k: solver.Value(v) == 1 for k, v in W.items()},
        {k: solver.Value(v) == 1 for k, v in x.items()},
    )


def _evaluate_schedule(
    ctx: dict[str, Any],
    worked_map: dict[tuple[int, int], bool],
    assign_map: dict[tuple[int, int, int], bool],
) -> dict[str, Any]:
    dates: list[date] = ctx["dates"]
    employees: list[Employee] = ctx["employees"]
    active_bps: list[BrandProcess] = ctx["active_bps"]
    bp_valid_assignments = ctx["bp_valid_assignments"]
    bp_all_assignments = ctx["bp_all_assignments"]
    approved_leave_dates = ctx["approved_leave_dates"]
    pending_leave_dates = ctx["pending_leave_dates"]
    hard_weekly_offs = ctx["hard_weekly_offs"]
    comp_off_dates = ctx["comp_off_dates"]
    temp_unavail_dates = ctx["temp_unavail_dates"]
    holiday_dates = ctx["holiday_dates"]
    emp_by_id = ctx["emp_by_id"]

    total_required_slots = 0
    total_covered_slots = 0
    gap_count = 0
    pref_violations = 0
    conflicts_data: list[dict[str, Any]] = []

    # Check single-resource brands with no backup employee
    for bp in active_bps:
        assigned = bp_all_assignments.get(bp.id, [])
        if len(assigned) == 1:
            conflicts_data.append(
                {
                    "conflict_date": dates[0],
                    "brand_id": bp.brand_id,
                    "process_id": bp.process_id,
                    "brand_process_id": bp.id,
                    "employee_id": assigned[0].employee_id,
                    "conflict_type": "no_backup_available",
                    "category": "warning",
                    "severity": "medium",
                    "blocks_publishing": False,
                    "required_staff": bp.working_rule.min_staffing if bp.working_rule else 1,
                    "assigned_staff": 1,
                    "description": f"{bp.brand.name} ({bp.process.code}) has only 1 assigned employee ({emp_by_id[assigned[0].employee_id].full_name}) and 0 backup staff.",
                    "ai_explanation": build_conflict_explanation(
                        "no_backup_available",
                        bp.brand.name,
                        bp.process.name,
                        bp.process.code,
                        dates[0],
                        1,
                        1,
                        emp_by_id[assigned[0].employee_id].full_name,
                    ),
                    "suggested_resolution": f"Designate an eligible backup employee from {bp.brand.pod.name if bp.brand.pod else 'another pod'} for {bp.process.code}.",
                }
            )

    # Check employee preferences & pending leaves
    fairness_summary = []
    off_counts = []
    work_counts = []
    for emp in employees:
        pref_dow = WEEKDAY_MAP.get(emp.weekly_off_preference.lower(), 6)
        w_days = 0
        wo_days = 0
        nr_days = 0
        lv_days = 0
        co_days = 0
        ho_days = 0
        for d_idx, d in enumerate(dates):
            if worked_map.get((emp.id, d_idx), False):
                w_days += 1
                if d.weekday() == pref_dow and d.weekday() not in hard_weekly_offs.get(emp.id, set()):
                    pref_violations += 1
                    conflicts_data.append(
                        {
                            "conflict_date": d,
                            "employee_id": emp.id,
                            "conflict_type": "preference_violation",
                            "category": "preference_violation",
                            "severity": "low",
                            "blocks_publishing": False,
                            "required_staff": 1,
                            "assigned_staff": 1,
                            "description": f"{emp.full_name} scheduled on preferred weekly off ({emp.weekly_off_preference.title()}) on {d.isoformat()}.",
                            "ai_explanation": build_conflict_explanation(
                                "preference_violation", None, None, None, d, 1, 1, emp.full_name
                            ),
                            "suggested_resolution": "Non-blocking: keep for client coverage or swap with backup if desired.",
                        }
                    )
                if d in pending_leave_dates.get(emp.id, set()):
                    conflicts_data.append(
                        {
                            "conflict_date": d,
                            "employee_id": emp.id,
                            "conflict_type": "pending_leave_risk",
                            "category": "warning",
                            "severity": "medium",
                            "blocks_publishing": False,
                            "required_staff": 1,
                            "assigned_staff": 1,
                            "description": f"{emp.full_name} is scheduled on {d.isoformat()} with a pending leave request.",
                            "ai_explanation": f"{emp.full_name} has a pending leave request on {d.isoformat()}. Approving this leave will create a shift conflict requiring backup coverage.",
                            "suggested_resolution": "Review pending leave request and pre-identify a backup candidate.",
                        }
                    )
            else:
                r = _get_non_working_reason(
                    emp, d, approved_leave_dates, hard_weekly_offs, comp_off_dates, temp_unavail_dates
                )
                if r == "leave":
                    lv_days += 1
                elif r == "comp_off":
                    co_days += 1
                elif r == "weekly_off":
                    wo_days += 1
                elif d in holiday_dates and r is None:
                    ho_days += 1
                else:
                    nr_days += 1
        work_counts.append(w_days)
        off_counts.append(wo_days)
        fairness_summary.append(
            {
                "employee_id": emp.id,
                "employee_code": emp.employee_code,
                "employee_name": emp.full_name,
                "pod_name": emp.pod.name if emp.pod else "Unassigned",
                "working_days": w_days,
                "weekly_off_days": wo_days,
                "not_required_days": nr_days,
                "leave_days": lv_days,
                "comp_off_days": co_days,
                "holiday_days": ho_days,
            }
        )

    # Check daily brand-process coverage
    for bp in active_bps:
        rule = bp.working_rule
        for d_idx, d in enumerate(dates):
            if not _does_process_operate(rule, d, holiday_dates):
                continue
            min_req = _get_min_staffing(rule, d)
            valid_list = bp_valid_assignments.get((bp.id, d), [])
            assigned_count = sum(
                1 for a in valid_list if assign_map.get((a.employee_id, bp.id, d_idx), False)
            )
            total_required_slots += min_req
            total_covered_slots += min(min_req, assigned_count)

            if assigned_count < min_req:
                gap_count += 1
                unavailable_reasons = []
                for a in valid_list:
                    emp = emp_by_id[a.employee_id]
                    r = _get_non_working_reason(
                        emp, d, approved_leave_dates, hard_weekly_offs, comp_off_dates, temp_unavail_dates
                    )
                    if r:
                        unavailable_reasons.append(f"{emp.full_name} ({r.replace('_', ' ')})")
                    else:
                        unavailable_reasons.append(f"{emp.full_name} (weekly limit / cross-brand cap)")

                ctype = "no_available_employee" if assigned_count == 0 else "understaffed"
                cat = "critical_conflict" if assigned_count == 0 else "coverage_gap"
                sev = "critical" if assigned_count == 0 else "high"
                desc = (
                    f"{bp.brand.name} ({bp.process.code}) requires {min_req} staff on {d.isoformat()}, "
                    f"assigned {assigned_count}."
                    + (f" Unavailable: {'; '.join(unavailable_reasons)}." if unavailable_reasons else " 0 eligible staff assigned.")
                )
                conflicts_data.append(
                    {
                        "conflict_date": d,
                        "brand_id": bp.brand_id,
                        "process_id": bp.process_id,
                        "brand_process_id": bp.id,
                        "conflict_type": ctype,
                        "category": cat,
                        "severity": sev,
                        "blocks_publishing": True,
                        "required_staff": min_req,
                        "assigned_staff": assigned_count,
                        "description": desc,
                        "ai_explanation": build_conflict_explanation(
                            ctype,
                            bp.brand.name,
                            bp.process.name,
                            bp.process.code,
                            d,
                            min_req,
                            assigned_count,
                            None,
                            unavailable_reasons,
                        ),
                        "suggested_resolution": f"Assign an eligible backup from {bp.brand.pod.name if bp.brand.pod else 'company pool'} for {bp.process.code}.",
                    }
                )

    for _a, emp, bp in ctx["eligibility_mismatches"]:
        conflicts_data.append(
            {
                "conflict_date": ctx["month_start"],
                "brand_id": bp.brand_id,
                "process_id": bp.process_id,
                "brand_process_id": bp.id,
                "employee_id": emp.id,
                "conflict_type": "ineligible_assignment",
                "category": "employee_conflict",
                "severity": "critical",
                "blocks_publishing": True,
                "required_staff": 1,
                "assigned_staff": 0,
                "description": f"{emp.full_name} is assigned to {bp.brand.name} ({bp.process.code}) but lacks {bp.process.code} eligibility.",
                "ai_explanation": build_conflict_explanation(
                    "ineligible_assignment",
                    bp.brand.name,
                    bp.process.name,
                    bp.process.code,
                    ctx["month_start"],
                    1,
                    0,
                    emp.full_name,
                ),
                "suggested_resolution": f"Grant {bp.process.code} eligibility to {emp.full_name} or reassign.",
            }
        )

    cov_pct = (
        round((total_covered_slots / total_required_slots) * 100, 2)
        if total_required_slots > 0
        else 100.0
    )
    blocking_count = sum(1 for c in conflicts_data if c["blocks_publishing"])
    critical_count = sum(1 for c in conflicts_data if c["severity"] == "critical")
    other_count = len(conflicts_data) - critical_count
    wo_spread = (max(off_counts) - min(off_counts)) if off_counts else 0
    avg_work = round(sum(work_counts) / len(work_counts), 1) if work_counts else 0.0

    return {
        "total_required_slots": total_required_slots,
        "total_covered_slots": total_covered_slots,
        "coverage_percentage": cov_pct,
        "gap_count": gap_count,
        "conflicts_data": conflicts_data,
        "blocking_count": blocking_count,
        "critical_count": critical_count,
        "other_count": other_count,
        "preference_violations": pref_violations,
        "weekly_off_spread": wo_spread,
        "avg_working_days": avg_work,
        "fairness_summary": fairness_summary,
    }


def generate_monthly_roster(
    db: Session,
    month: int,
    year: int,
    scope_type: str = "company",
    pod_id: int | None = None,
    name: str | None = None,
    strategy: str = "max_coverage",
    prefer_ortools: bool = True,
    actor: str = "Operations Manager",
) -> RosterRun:
    ctx = _load_scheduling_context(db, month, year, scope_type, pod_id)
    if prefer_ortools and ORTOOLS_AVAILABLE:
        engine_used = "ortools_cpsat"
        worked_map, assign_map = _solve_with_ortools(ctx, strategy=strategy)
    else:
        engine_used = "deterministic_constraint_solver"
        worked_map, assign_map = _solve_deterministic(ctx, strategy=strategy)

    eval_res = _evaluate_schedule(ctx, worked_map, assign_map)
    existing_versions = (
        db.query(RosterRun)
        .filter(
            RosterRun.month == month,
            RosterRun.year == year,
            RosterRun.scope_type == scope_type,
            RosterRun.pod_id == (pod_id if scope_type == "pod" else None),
        )
        .count()
    )

    month_label = calendar.month_name[month]
    strat_label = STRATEGY_METADATA.get(strategy, {}).get("label", strategy).split(":")[0]
    run_name = name or f"{month_label} {year} Roster ({scope_type.upper()} • {strat_label})"

    initial_status = "validated" if eval_res["blocking_count"] == 0 else "generated"
    roster_run = RosterRun(
        name=run_name,
        month=month,
        year=year,
        scope_type=scope_type,
        pod_id=pod_id if scope_type == "pod" else None,
        status=initial_status,
        strategy=strategy,
        version=existing_versions + 1,
        total_required_slots=eval_res["total_required_slots"],
        total_covered_slots=eval_res["total_covered_slots"],
        coverage_percentage=eval_res["coverage_percentage"],
        conflict_count=len(eval_res["conflicts_data"]),
        gap_count=eval_res["gap_count"],
        engine_used=engine_used,
        generated_by=actor,
        validated_at=datetime.now(timezone.utc) if initial_status == "validated" else None,
    )
    db.add(roster_run)
    db.flush()

    dates = ctx["dates"]
    employees = ctx["employees"]
    bp_by_id = ctx["bp_by_id"]
    bp_valid_assignments = ctx["bp_valid_assignments"]
    approved_leave_dates = ctx["approved_leave_dates"]
    hard_weekly_offs = ctx["hard_weekly_offs"]
    comp_off_dates = ctx["comp_off_dates"]
    temp_unavail_dates = ctx["temp_unavail_dates"]
    holiday_dates = ctx["holiday_dates"]
    holiday_names = ctx["holiday_names"]

    emp_day_bps: dict[tuple[int, int], list[tuple[int, Assignment]]] = defaultdict(list)
    for (bp_id, d), valid_list in bp_valid_assignments.items():
        d_idx = d.day - 1
        for a in valid_list:
            if assign_map.get((a.employee_id, bp_id, d_idx), False):
                emp_day_bps[(a.employee_id, d_idx)].append((bp_id, a))

    assignment_rows: list[RosterAssignment] = []
    for emp in employees:
        for d_idx, d in enumerate(dates):
            if worked_map.get((emp.id, d_idx), False):
                chosen = emp_day_bps.get((emp.id, d_idx), [])
                for bp_id, a in chosen:
                    bp = bp_by_id[bp_id]
                    hrs = bp.working_rule.required_working_hours if bp.working_rule else 8.0
                    assignment_rows.append(
                        RosterAssignment(
                            roster_run_id=roster_run.id,
                            assignment_date=d,
                            employee_id=emp.id,
                            brand_id=bp.brand_id,
                            process_id=bp.process_id,
                            brand_process_id=bp.id,
                            shift_status="working",
                            hours=round(hrs / max(1, len(chosen)), 2) if len(chosen) > 1 else hrs,
                            is_manual_override=False,
                            notes=f"{a.assignment_role.title()} assignment",
                        )
                    )
            else:
                reason = _get_non_working_reason(
                    emp, d, approved_leave_dates, hard_weekly_offs, comp_off_dates, temp_unavail_dates
                )
                if reason is None:
                    reason = "holiday_off" if d in holiday_dates else "not_required"
                note = holiday_names.get(d) if reason == "holiday_off" else None
                assignment_rows.append(
                    RosterAssignment(
                        roster_run_id=roster_run.id,
                        assignment_date=d,
                        employee_id=emp.id,
                        shift_status=reason,
                        hours=0.0,
                        is_manual_override=False,
                        notes=note,
                    )
                )

    conflict_rows = [
        RosterConflict(roster_run_id=roster_run.id, **c)
        for c in eval_res["conflicts_data"]
    ]
    db.add_all(assignment_rows)
    db.add_all(conflict_rows)

    record_audit(
        db=db,
        entity_type="roster_run",
        entity_id=roster_run.id,
        action="generate",
        actor=actor,
        summary=f"Generated {run_name} v{roster_run.version}: {roster_run.coverage_percentage}% coverage, {roster_run.gap_count} gaps",
        new_value=f"status={initial_status}, coverage={roster_run.coverage_percentage}%",
        details={
            "month": month,
            "year": year,
            "scope_type": scope_type,
            "pod_id": pod_id,
            "strategy": strategy,
            "engine_used": engine_used,
            "coverage_percentage": roster_run.coverage_percentage,
            "gap_count": roster_run.gap_count,
        },
    )

    if roster_run.gap_count > 0:
        create_notification(
            db,
            title=f"Coverage Gaps in {run_name}",
            message=f"{roster_run.gap_count} uncovered operating slot(s) and {eval_res['blocking_count']} blocking conflict(s) detected.",
            category="coverage_gap",
            severity="critical" if eval_res["critical_count"] > 0 else "warning",
            entity_type="roster_run",
            entity_id=roster_run.id,
        )

    db.commit()
    db.refresh(roster_run)
    return roster_run


def compare_roster_plans(
    db: Session,
    month: int,
    year: int,
    scope_type: str = "company",
    pod_id: int | None = None,
) -> list[dict[str, Any]]:
    ctx = _load_scheduling_context(db, month, year, scope_type, pod_id)
    results = []
    for strategy in ("max_coverage", "weekly_off_fairness", "balanced_preferences"):
        if ORTOOLS_AVAILABLE:
            worked_map, assign_map = _solve_with_ortools(ctx, strategy=strategy)
        else:
            worked_map, assign_map = _solve_deterministic(ctx, strategy=strategy)
        ev = _evaluate_schedule(ctx, worked_map, assign_map)
        meta = STRATEGY_METADATA[strategy]
        eligible = ev["blocking_count"] == 0
        results.append(
            {
                "strategy": strategy,
                "label": meta["label"],
                "description": meta["description"],
                "coverage_percentage": ev["coverage_percentage"],
                "total_required_slots": ev["total_required_slots"],
                "total_covered_slots": ev["total_covered_slots"],
                "critical_conflicts": ev["critical_count"],
                "other_conflicts": ev["other_count"],
                "preference_violations": ev["preference_violations"],
                "weekly_off_spread": ev["weekly_off_spread"],
                "avg_working_days": ev["avg_working_days"],
                "validation_status": "Valid (Ready for Approval)" if eligible else f"Blocked ({ev['blocking_count']} blocking conflicts)",
                "eligible_for_approval": eligible,
                "fairness_summary": ev["fairness_summary"],
            }
        )
    return results
