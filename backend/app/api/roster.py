import calendar
from collections import defaultdict
from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import (
    Brand,
    BrandProcess,
    Employee,
    Leave,
    PublicHoliday,
    RosterAssignment,
    RosterConflict,
    RosterRun,
    User,
)
from app.scheduling import (
    apply_backup_recommendation,
    build_fairness_summary,
    compare_roster_plans,
    generate_monthly_roster,
    recommend_backups,
    repair_roster,
    revalidate_roster,
)
from app.scheduling.engine import _does_process_operate, _get_min_staffing, build_conflict_explanation
from app.schemas import (
    ApplyBackupRequest,
    BackupCandidateOut,
    BrandProcessCoverageRow,
    PlanComparisonOut,
    RosterApprovalRequest,
    RosterAssignmentOut,
    RosterAssignmentUpdate,
    RosterCompareRequest,
    RosterConflictOut,
    RosterGenerateRequest,
    RosterRejectRequest,
    RosterRunDetailOut,
    RosterRunSummaryOut,
)
from app.utils.audit import record_audit
from app.utils.notifications import create_notification
from app.utils.security import require_roles

router = APIRouter(tags=["Roster & Conflicts"])


def _blocking_count(db: Session, run_id: int) -> int:
    return (
        db.query(RosterConflict)
        .filter(
            RosterConflict.roster_run_id == run_id,
            RosterConflict.blocks_publishing.is_(True),
            RosterConflict.is_resolved.is_(False),
        )
        .count()
    )


def _serialize_run_summary(run: RosterRun, db: Session) -> RosterRunSummaryOut:
    return RosterRunSummaryOut(
        id=run.id,
        name=run.name,
        month=run.month,
        year=run.year,
        scope_type=run.scope_type,
        pod_id=run.pod_id,
        pod_name=run.pod.name if run.pod else None,
        status=run.status,
        strategy=run.strategy,
        version=run.version,
        total_required_slots=run.total_required_slots,
        total_covered_slots=run.total_covered_slots,
        coverage_percentage=run.coverage_percentage,
        conflict_count=run.conflict_count,
        gap_count=run.gap_count,
        blocking_conflict_count=_blocking_count(db, run.id),
        engine_used=run.engine_used,
        generated_by=run.generated_by,
        submitted_by=run.submitted_by,
        approved_by=run.approved_by,
        rejection_reason=run.rejection_reason,
        validated_at=run.validated_at,
        published_at=run.published_at,
        notes=run.notes,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


def _serialize_conflict(c: RosterConflict) -> RosterConflictOut:
    return RosterConflictOut(
        id=c.id,
        roster_run_id=c.roster_run_id,
        conflict_date=c.conflict_date,
        brand_id=c.brand_id,
        brand_name=c.brand.name if c.brand else None,
        process_id=c.process_id,
        process_code=c.process.code if c.process else None,
        process_name=c.process.name if c.process else None,
        brand_process_id=c.brand_process_id,
        employee_id=c.employee_id,
        employee_name=c.employee.full_name if c.employee else None,
        conflict_type=c.conflict_type,
        category=c.category,
        severity=c.severity,
        blocks_publishing=c.blocks_publishing,
        required_staff=c.required_staff,
        assigned_staff=c.assigned_staff,
        description=c.description,
        ai_explanation=c.ai_explanation,
        suggested_resolution=c.suggested_resolution,
        is_resolved=c.is_resolved,
    )


def _build_coverage_breakdown(db: Session, run: RosterRun) -> list[BrandProcessCoverageRow]:
    num_days = calendar.monthrange(run.year, run.month)[1]
    dates = [date(run.year, run.month, d) for d in range(1, num_days + 1)]
    holidays = {
        h.holiday_date
        for h in db.query(PublicHoliday)
        .filter(
            PublicHoliday.is_active.is_(True),
            PublicHoliday.holiday_date >= dates[0],
            PublicHoliday.holiday_date <= dates[-1],
        )
        .all()
    }

    brand_query = (
        db.query(Brand)
        .options(
            joinedload(Brand.brand_processes).joinedload(BrandProcess.process),
            joinedload(Brand.brand_processes).joinedload(BrandProcess.working_rule),
        )
        .filter(Brand.operational_status == "active")
    )
    if run.scope_type == "pod" and run.pod_id is not None:
        brand_query = brand_query.filter(Brand.pod_id == run.pod_id)
    brands = brand_query.order_by(Brand.name).all()

    counts_by_bp_day: dict[tuple[int, date], int] = defaultdict(int)
    for ra in run.assignments:
        if ra.shift_status == "working" and ra.brand_process_id is not None:
            counts_by_bp_day[(ra.brand_process_id, ra.assignment_date)] += 1

    rows: list[BrandProcessCoverageRow] = []
    for b in brands:
        for bp in b.brand_processes:
            if not bp.is_active or not bp.process or not bp.process.is_active:
                continue
            rule = bp.working_rule
            op_days = 0
            req_slots = 0
            cov_slots = 0
            for d in dates:
                if _does_process_operate(rule, d, holidays):
                    min_req = _get_min_staffing(rule, d)
                    op_days += 1
                    req_slots += min_req
                    cov_slots += min(min_req, counts_by_bp_day.get((bp.id, d), 0))
            gap = max(0, req_slots - cov_slots)
            pct = round((cov_slots / req_slots) * 100, 1) if req_slots > 0 else 100.0
            rows.append(
                BrandProcessCoverageRow(
                    brand_id=b.id,
                    brand_name=b.name,
                    brand_code=b.code,
                    process_id=bp.process_id,
                    process_code=bp.process.code,
                    process_name=bp.process.name,
                    brand_process_id=bp.id,
                    operating_days=op_days,
                    required_slots=req_slots,
                    covered_slots=cov_slots,
                    gap_slots=gap,
                    coverage_percentage=pct,
                )
            )
    return rows


@router.post("/roster/generate", response_model=RosterRunDetailOut, status_code=status.HTTP_201_CREATED)
def generate_roster(
    payload: RosterGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager")),
):
    if payload.scope_type == "pod" and payload.pod_id is None:
        raise HTTPException(status_code=400, detail="pod_id is required when scope_type is 'pod'")
    run = generate_monthly_roster(
        db=db,
        month=payload.month,
        year=payload.year,
        scope_type=payload.scope_type,
        pod_id=payload.pod_id,
        name=payload.name,
        strategy=payload.strategy,
        prefer_ortools=payload.prefer_ortools,
        actor=current_user.full_name,
    )
    return get_roster_detail(run.id, db)


@router.post("/roster/compare", response_model=list[PlanComparisonOut])
def compare_plans(
    payload: RosterCompareRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    if payload.scope_type == "pod" and payload.pod_id is None:
        raise HTTPException(status_code=400, detail="pod_id is required when scope_type is 'pod'")
    return compare_roster_plans(
        db=db,
        month=payload.month,
        year=payload.year,
        scope_type=payload.scope_type,
        pod_id=payload.pod_id,
    )


@router.get("/roster", response_model=list[RosterRunSummaryOut])
def list_rosters(db: Session = Depends(get_db)):
    runs = (
        db.query(RosterRun)
        .options(joinedload(RosterRun.pod))
        .order_by(RosterRun.year.desc(), RosterRun.month.desc(), RosterRun.id.desc())
        .all()
    )
    return [_serialize_run_summary(r, db) for r in runs]


@router.get("/roster/{roster_id}", response_model=RosterRunDetailOut)
def get_roster_detail(roster_id: int, db: Session = Depends(get_db)):
    run = (
        db.query(RosterRun)
        .options(
            joinedload(RosterRun.pod),
            joinedload(RosterRun.assignments).joinedload(RosterAssignment.employee).joinedload(Employee.pod),
            joinedload(RosterRun.assignments).joinedload(RosterAssignment.brand),
            joinedload(RosterRun.assignments).joinedload(RosterAssignment.process),
            joinedload(RosterRun.conflicts).joinedload(RosterConflict.brand),
            joinedload(RosterRun.conflicts).joinedload(RosterConflict.process),
            joinedload(RosterRun.conflicts).joinedload(RosterConflict.employee),
        )
        .filter(RosterRun.id == roster_id)
        .first()
    )
    if not run:
        raise HTTPException(status_code=404, detail="Roster run not found")

    assignments_out = [
        RosterAssignmentOut(
            id=ra.id,
            roster_run_id=ra.roster_run_id,
            assignment_date=ra.assignment_date,
            employee_id=ra.employee_id,
            employee_code=ra.employee.employee_code if ra.employee else "",
            employee_name=ra.employee.full_name if ra.employee else "",
            pod_id=ra.employee.pod_id if ra.employee else None,
            pod_name=ra.employee.pod.name if ra.employee and ra.employee.pod else None,
            brand_id=ra.brand_id,
            brand_name=ra.brand.name if ra.brand else None,
            process_id=ra.process_id,
            process_code=ra.process.code if ra.process else None,
            process_name=ra.process.name if ra.process else None,
            brand_process_id=ra.brand_process_id,
            shift_status=ra.shift_status,
            hours=ra.hours,
            is_manual_override=ra.is_manual_override,
            notes=ra.notes,
        )
        for ra in sorted(run.assignments, key=lambda x: (x.assignment_date, x.employee_id))
    ]
    conflicts_out = [
        _serialize_conflict(c)
        for c in sorted(run.conflicts, key=lambda x: (x.is_resolved, not x.blocks_publishing, x.conflict_date, x.id))
    ]
    breakdown = _build_coverage_breakdown(db, run)
    emps = db.query(Employee).options(joinedload(Employee.pod)).filter(Employee.employment_status == "active").all()
    if run.scope_type == "pod" and run.pod_id is not None:
        emp_ids_in_run = {ra.employee_id for ra in run.assignments}
        emps = [e for e in emps if e.pod_id == run.pod_id or e.id in emp_ids_in_run]
    fairness = build_fairness_summary(run, emps)

    summary = _serialize_run_summary(run, db)
    return RosterRunDetailOut(
        **summary.model_dump(),
        assignments=assignments_out,
        conflicts=conflicts_out,
        coverage_breakdown=breakdown,
        fairness_summary=fairness,
    )


@router.post("/roster/{roster_id}/validate", response_model=RosterRunDetailOut)
def validate_roster_endpoint(
    roster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    try:
        revalidate_roster(db, roster_id, actor=current_user.full_name, reason="Manager-triggered validation")
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return get_roster_detail(roster_id, db)


@router.post("/roster/{roster_id}/repair", response_model=RosterRunDetailOut)
def repair_roster_endpoint(
    roster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    try:
        repair_roster(db, roster_id, actor=current_user.full_name)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return get_roster_detail(roster_id, db)


@router.post("/roster/{roster_id}/submit-approval", response_model=RosterRunSummaryOut)
def submit_roster_for_approval(
    roster_id: int,
    payload: RosterApprovalRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    run = revalidate_roster(db, roster_id, actor=current_user.full_name, reason="Pre-submission validation")
    blocking = _blocking_count(db, run.id)
    if blocking > 0:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot submit roster with {blocking} unresolved blocking conflict(s). Resolve or repair gaps first.",
        )
    actor = current_user.full_name or (payload.actor if payload else "Operations Manager")
    prev = run.status
    run.status = "pending_approval"
    run.submitted_by = actor
    record_audit(
        db,
        entity_type="roster_run",
        entity_id=run.id,
        action="submit_approval",
        actor=actor,
        summary=f"Submitted '{run.name}' for approval",
        previous_value=prev,
        new_value="pending_approval",
    )
    create_notification(
        db,
        title="Roster Submitted for Approval",
        message=f"'{run.name}' ({run.coverage_percentage}% coverage) is awaiting Pod Lead / Manager approval.",
        category="approval",
        severity="info",
        entity_type="roster_run",
        entity_id=run.id,
    )
    db.commit()
    db.refresh(run)
    return _serialize_run_summary(run, db)


@router.post("/roster/{roster_id}/approve", response_model=RosterRunSummaryOut)
def approve_roster(
    roster_id: int,
    payload: RosterApprovalRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    run = revalidate_roster(db, roster_id, actor=current_user.full_name, reason="Pre-approval validation")
    blocking = _blocking_count(db, run.id)
    if blocking > 0:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot approve roster with {blocking} unresolved blocking conflict(s).",
        )
    actor = current_user.full_name or (payload.actor if payload else "Pod Lead")
    prev = run.status
    run.status = "approved"
    run.approved_by = actor
    run.rejection_reason = None
    record_audit(
        db,
        entity_type="roster_run",
        entity_id=run.id,
        action="approve",
        actor=actor,
        summary=f"Approved roster '{run.name}'",
        previous_value=prev,
        new_value="approved",
        reason=payload.notes if payload else None,
    )
    create_notification(
        db,
        title="Roster Approved",
        message=f"'{run.name}' has been approved by {actor} and is ready to publish.",
        category="approval",
        severity="success",
        entity_type="roster_run",
        entity_id=run.id,
    )
    db.commit()
    db.refresh(run)
    return _serialize_run_summary(run, db)


@router.post("/roster/{roster_id}/reject", response_model=RosterRunSummaryOut)
def reject_roster(
    roster_id: int,
    payload: RosterRejectRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    run = db.query(RosterRun).options(joinedload(RosterRun.pod)).filter(RosterRun.id == roster_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Roster run not found")
    prev = run.status
    run.status = "rejected"
    run.rejection_reason = payload.reason
    actor = current_user.full_name or payload.actor
    record_audit(
        db,
        entity_type="roster_run",
        entity_id=run.id,
        action="reject",
        actor=actor,
        summary=f"Rejected roster '{run.name}'",
        previous_value=prev,
        new_value="rejected",
        reason=payload.reason,
    )
    create_notification(
        db,
        title="Roster Rejected",
        message=f"'{run.name}' was rejected by {actor}: {payload.reason}",
        category="approval",
        severity="warning",
        entity_type="roster_run",
        entity_id=run.id,
    )
    db.commit()
    db.refresh(run)
    return _serialize_run_summary(run, db)


@router.put("/roster/{roster_id}/publish", response_model=RosterRunSummaryOut)
def publish_roster(
    roster_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager")),
):
    run = revalidate_roster(db, roster_id, actor=current_user.full_name, reason="Pre-publish validation")
    blocking = _blocking_count(db, run.id)
    if blocking > 0:
        raise HTTPException(
            status_code=400,
            detail=f"Publishing blocked: {blocking} unresolved blocking conflict(s) remain. Resolve gaps before publishing.",
        )
    prev = run.status
    run.status = "published"
    run.published_at = datetime.now(timezone.utc)
    if not run.approved_by:
        run.approved_by = current_user.full_name
    record_audit(
        db,
        entity_type="roster_run",
        entity_id=run.id,
        action="publish",
        actor=current_user.full_name,
        summary=f"Published roster '{run.name}' (v{run.version})",
        previous_value=prev,
        new_value="published",
    )
    create_notification(
        db,
        title="Roster Published",
        message=f"'{run.name}' (v{run.version}) is now live with {run.coverage_percentage}% coverage.",
        category="approval",
        severity="success",
        entity_type="roster_run",
        entity_id=run.id,
    )
    db.commit()
    db.refresh(run)
    return _serialize_run_summary(run, db)


@router.get("/roster/{roster_id}/backup-recommendations", response_model=list[BackupCandidateOut])
def get_backup_recommendations(
    roster_id: int,
    target_date: date = Query(...),
    brand_process_id: int = Query(...),
    db: Session = Depends(get_db),
):
    try:
        return recommend_backups(db, roster_id, target_date, brand_process_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/roster/{roster_id}/apply-backup", response_model=RosterRunDetailOut)
def apply_backup(
    roster_id: int,
    payload: ApplyBackupRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    try:
        apply_backup_recommendation(
            db=db,
            roster_run_id=roster_id,
            assignment_date=payload.assignment_date,
            brand_process_id=payload.brand_process_id,
            employee_id=payload.employee_id,
            replace_assignment_id=payload.replace_assignment_id,
            reason=payload.reason,
            actor=current_user.full_name,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return get_roster_detail(roster_id, db)


@router.put("/roster/assignments/{assignment_id}", response_model=RosterAssignmentOut)
def update_roster_assignment(
    assignment_id: int,
    payload: RosterAssignmentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    ra = (
        db.query(RosterAssignment)
        .options(
            joinedload(RosterAssignment.employee).joinedload(Employee.pod),
            joinedload(RosterAssignment.brand),
            joinedload(RosterAssignment.process),
        )
        .filter(RosterAssignment.id == assignment_id)
        .first()
    )
    if not ra:
        raise HTTPException(status_code=404, detail="Roster assignment not found")

    prev_val = f"emp={ra.employee.full_name if ra.employee else ra.employee_id}, status={ra.shift_status}"
    target_emp_id = payload.employee_id if payload.employee_id is not None else ra.employee_id
    target_status = payload.shift_status if payload.shift_status is not None else ra.shift_status

    emp = (
        db.query(Employee)
        .options(joinedload(Employee.eligible_processes), joinedload(Employee.pod))
        .filter(Employee.id == target_emp_id)
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    if target_status == "working":
        approved_leave = (
            db.query(Leave)
            .filter(
                Leave.employee_id == target_emp_id,
                Leave.status == "approved",
                Leave.start_date <= ra.assignment_date,
                Leave.end_date >= ra.assignment_date,
            )
            .first()
        )
        if approved_leave:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot schedule {emp.full_name} on {ra.assignment_date}: employee has approved leave.",
            )
        if ra.process_id and ra.process_id not in {p.id for p in emp.eligible_processes}:
            raise HTTPException(
                status_code=400,
                detail=f"{emp.full_name} is not eligible for process {ra.process.code if ra.process else ra.process_id}.",
            )

    ra.employee_id = target_emp_id
    ra.shift_status = target_status
    if payload.hours is not None:
        ra.hours = payload.hours
    elif target_status != "working":
        ra.hours = 0.0
    if payload.notes is not None:
        ra.notes = payload.notes
    ra.is_manual_override = True

    record_audit(
        db,
        entity_type="roster_assignment",
        entity_id=ra.id,
        action="manual_override",
        actor=current_user.full_name,
        summary=f"Manual roster edit on {ra.assignment_date}: {emp.full_name} -> {ra.shift_status}",
        previous_value=prev_val,
        new_value=f"emp={emp.full_name}, status={ra.shift_status}",
        reason=payload.notes,
    )
    db.commit()
    revalidate_roster(
        db,
        ra.roster_run_id,
        actor=current_user.full_name,
        reason="Revalidation after manual cell override",
    )
    db.refresh(ra)
    return RosterAssignmentOut(
        id=ra.id,
        roster_run_id=ra.roster_run_id,
        assignment_date=ra.assignment_date,
        employee_id=emp.id,
        employee_code=emp.employee_code,
        employee_name=emp.full_name,
        pod_id=emp.pod_id,
        pod_name=emp.pod.name if emp.pod else None,
        brand_id=ra.brand_id,
        brand_name=ra.brand.name if ra.brand else None,
        process_id=ra.process_id,
        process_code=ra.process.code if ra.process else None,
        process_name=ra.process.name if ra.process else None,
        brand_process_id=ra.brand_process_id,
        shift_status=ra.shift_status,
        hours=ra.hours,
        is_manual_override=ra.is_manual_override,
        notes=ra.notes,
    )


@router.get("/conflicts", response_model=list[RosterConflictOut])
def list_conflicts(
    roster_run_id: int | None = Query(default=None),
    month: int | None = Query(default=None),
    year: int | None = Query(default=None),
    brand_id: int | None = Query(default=None),
    process_id: int | None = Query(default=None),
    pod_id: int | None = Query(default=None),
    employee_id: int | None = Query(default=None),
    severity: str | None = Query(default=None),
    category: str | None = Query(default=None),
    resolved: bool | None = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(RosterConflict).options(
        joinedload(RosterConflict.brand),
        joinedload(RosterConflict.process),
        joinedload(RosterConflict.employee),
    )
    if roster_run_id is not None:
        query = query.filter(RosterConflict.roster_run_id == roster_run_id)
    if month is not None and year is not None:
        start = date(year, month, 1)
        end = date(year, month, calendar.monthrange(year, month)[1])
        query = query.filter(RosterConflict.conflict_date >= start, RosterConflict.conflict_date <= end)
    if brand_id is not None:
        query = query.filter(RosterConflict.brand_id == brand_id)
    if process_id is not None:
        query = query.filter(RosterConflict.process_id == process_id)
    if pod_id is not None:
        query = query.filter(RosterConflict.brand.has(Brand.pod_id == pod_id))
    if employee_id is not None:
        query = query.filter(RosterConflict.employee_id == employee_id)
    if severity:
        query = query.filter(RosterConflict.severity == severity)
    if category:
        query = query.filter(RosterConflict.category == category)
    if resolved is not None:
        query = query.filter(RosterConflict.is_resolved == resolved)
    rows = query.order_by(
        RosterConflict.is_resolved,
        RosterConflict.blocks_publishing.desc(),
        RosterConflict.conflict_date,
        RosterConflict.id,
    ).all()
    return [_serialize_conflict(c) for c in rows]


@router.get("/conflicts/{conflict_id}/explain")
def explain_conflict_endpoint(conflict_id: int, db: Session = Depends(get_db)):
    c = (
        db.query(RosterConflict)
        .options(
            joinedload(RosterConflict.brand),
            joinedload(RosterConflict.process),
            joinedload(RosterConflict.employee),
        )
        .filter(RosterConflict.id == conflict_id)
        .first()
    )
    if not c:
        raise HTTPException(status_code=404, detail="Conflict not found")
    explanation = c.ai_explanation or build_conflict_explanation(
        c.conflict_type,
        c.brand.name if c.brand else None,
        c.process.name if c.process else None,
        c.process.code if c.process else None,
        c.conflict_date,
        c.required_staff,
        c.assigned_staff,
        c.employee.full_name if c.employee else None,
    )
    return {
        "conflict_id": c.id,
        "explanation": explanation,
        "suggested_resolution": c.suggested_resolution,
        "blocks_publishing": c.blocks_publishing,
    }


@router.put("/conflicts/{conflict_id}/resolve", response_model=RosterConflictOut)
def resolve_conflict(
    conflict_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    c = (
        db.query(RosterConflict)
        .options(
            joinedload(RosterConflict.brand),
            joinedload(RosterConflict.process),
            joinedload(RosterConflict.employee),
        )
        .filter(RosterConflict.id == conflict_id)
        .first()
    )
    if not c:
        raise HTTPException(status_code=404, detail="Conflict not found")
    c.is_resolved = not c.is_resolved
    record_audit(
        db,
        entity_type="roster_conflict",
        entity_id=c.id,
        action="resolve" if c.is_resolved else "reopen",
        actor=current_user.full_name,
        summary=f"Marked conflict #{c.id} as {'resolved' if c.is_resolved else 'unresolved'}",
    )
    db.commit()
    db.refresh(c)
    return _serialize_conflict(c)
