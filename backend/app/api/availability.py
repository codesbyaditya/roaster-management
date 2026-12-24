from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import (
    Employee,
    EmployeeAvailability,
    Leave,
    PublicHoliday,
    RosterAssignment,
    RosterConflict,
    RosterRun,
    User,
)
from app.scheduling import revalidate_roster
from app.schemas import (
    EmployeeAvailabilityCreate,
    EmployeeAvailabilityOut,
    LeaveCreate,
    LeaveOut,
    LeaveUpdate,
    MessageResponse,
    PublicHolidayCreate,
    PublicHolidayOut,
)
from app.utils.audit import record_audit
from app.utils.notifications import create_notification
from app.utils.security import get_current_user, require_roles

router = APIRouter(tags=["Leaves & Availability"])


def _serialize_leave(lv: Leave) -> LeaveOut:
    return LeaveOut(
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


def _flag_leave_conflicts_on_rosters(db: Session, lv: Leave, emp: Employee) -> int:
    """When a leave is approved after rosters exist, detect impacted shifts and create conflicts."""
    overlapping_shifts = (
        db.query(RosterAssignment)
        .options(joinedload(RosterAssignment.brand), joinedload(RosterAssignment.process))
        .filter(
            RosterAssignment.employee_id == lv.employee_id,
            RosterAssignment.shift_status == "working",
            RosterAssignment.assignment_date >= lv.start_date,
            RosterAssignment.assignment_date <= lv.end_date,
        )
        .all()
    )
    created = 0
    impacted_run_ids = set()
    for shift in overlapping_shifts:
        impacted_run_ids.add(shift.roster_run_id)
        existing = (
            db.query(RosterConflict)
            .filter(
                RosterConflict.roster_run_id == shift.roster_run_id,
                RosterConflict.conflict_date == shift.assignment_date,
                RosterConflict.brand_process_id == shift.brand_process_id,
                RosterConflict.employee_id == lv.employee_id,
                RosterConflict.conflict_type == "leave_conflict",
            )
            .first()
        )
        if not existing:
            brand_name = shift.brand.name if shift.brand else "Brand"
            proc_code = shift.process.code if shift.process else "Process"
            db.add(
                RosterConflict(
                    roster_run_id=shift.roster_run_id,
                    conflict_date=shift.assignment_date,
                    brand_id=shift.brand_id,
                    process_id=shift.process_id,
                    brand_process_id=shift.brand_process_id,
                    employee_id=lv.employee_id,
                    conflict_type="leave_conflict",
                    severity="critical",
                    required_staff=1,
                    assigned_staff=0,
                    description=(
                        f"{emp.full_name} has approved {lv.leave_type} leave on "
                        f"{shift.assignment_date.isoformat()}, leaving {brand_name} ({proc_code}) uncovered."
                    ),
                    suggested_resolution="Reassign shift to a backup employee or regenerate the monthly roster.",
                )
            )
            created += 1

    for run_id in impacted_run_ids:
        run = db.query(RosterRun).filter(RosterRun.id == run_id).first()
        if run:
            run.conflict_count = db.query(RosterConflict).filter(
                RosterConflict.roster_run_id == run_id, RosterConflict.is_resolved.is_(False)
            ).count() + created
    return created


@router.get("/leaves", response_model=list[LeaveOut])
def list_leaves(
    employee_id: int | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    query = db.query(Leave).options(
        joinedload(Leave.employee).joinedload(Employee.pod)
    )
    if employee_id is not None:
        query = query.filter(Leave.employee_id == employee_id)
    if status_filter:
        query = query.filter(Leave.status == status_filter)
    rows = query.order_by(Leave.start_date.desc(), Leave.id.desc()).all()
    return [_serialize_leave(r) for r in rows]


@router.post("/leaves", response_model=LeaveOut, status_code=status.HTTP_201_CREATED)
def create_leave(
    payload: LeaveCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="end_date must be on or after start_date")
    if current_user.role == "employee":
        if not current_user.employee_id or payload.employee_id != current_user.employee_id:
            raise HTTPException(
                status_code=403, detail="Employees can only submit leave requests for themselves."
            )
        if payload.status != "pending":
            raise HTTPException(
                status_code=403, detail="Employees can only submit pending leave requests."
            )
    emp = db.query(Employee).filter(Employee.id == payload.employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    lv = Leave(
        employee_id=payload.employee_id,
        leave_type=payload.leave_type,
        start_date=payload.start_date,
        end_date=payload.end_date,
        status=payload.status,
        reason=payload.reason,
        reviewed_by=current_user.full_name if payload.status in ("approved", "rejected") else None,
        reviewed_at=datetime.now(timezone.utc) if payload.status in ("approved", "rejected") else None,
    )
    db.add(lv)
    db.flush()

    if lv.status == "approved":
        _flag_leave_conflicts_on_rosters(db, lv, emp)

    record_audit(
        db,
        entity_type="leave",
        entity_id=lv.id,
        action="create",
        summary=f"Leave ({lv.leave_type}, {lv.status}) created for {emp.full_name} ({lv.start_date} to {lv.end_date})",
    )
    db.commit()
    lv = (
        db.query(Leave)
        .options(joinedload(Leave.employee).joinedload(Employee.pod))
        .filter(Leave.id == lv.id)
        .first()
    )
    return _serialize_leave(lv)


@router.put("/leaves/{leave_id}", response_model=LeaveOut)
def update_leave(
    leave_id: int,
    payload: LeaveUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    lv = db.query(Leave).options(joinedload(Leave.employee)).filter(Leave.id == leave_id).first()
    if not lv:
        raise HTTPException(status_code=404, detail="Leave not found")

    prev_status = lv.status
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(lv, k, v)

    if lv.end_date < lv.start_date:
        raise HTTPException(status_code=400, detail="end_date must be on or after start_date")

    if "status" in data and data["status"] in ("approved", "rejected") and prev_status != data["status"]:
        lv.reviewed_by = payload.reviewed_by or current_user.full_name
        lv.reviewed_at = datetime.now(timezone.utc)

    impacted_count = 0
    impacted_run_ids: set[int] = set()
    if lv.status == "approved" and prev_status != "approved":
        impacted_count = _flag_leave_conflicts_on_rosters(db, lv, lv.employee)
        overlapping_runs = (
            db.query(RosterAssignment.roster_run_id)
            .filter(
                RosterAssignment.employee_id == lv.employee_id,
                RosterAssignment.assignment_date >= lv.start_date,
                RosterAssignment.assignment_date <= lv.end_date,
            )
            .distinct()
            .all()
        )
        impacted_run_ids = {r[0] for r in overlapping_runs}

    if "status" in data and data["status"] in ("approved", "rejected") and prev_status != data["status"]:
        create_notification(
            db,
            title=f"Leave {lv.status.title()}: {lv.employee.full_name}",
            message=f"{lv.leave_type.replace('_', ' ').title()} ({lv.start_date} to {lv.end_date}) {lv.status}."
            + (f" Impacted {impacted_count} scheduled shift(s)." if impacted_count else ""),
            category="leave",
            severity="warning" if impacted_count > 0 else "info",
            entity_type="leave",
            entity_id=lv.id,
        )

    record_audit(
        db,
        entity_type="leave",
        entity_id=lv.id,
        action=lv.status if "status" in data else "update",
        summary=f"Leave #{lv.id} for {lv.employee.full_name} updated to {lv.status}"
        + (f" (flagged {impacted_count} roster conflicts)" if impacted_count else ""),
        previous_value=prev_status,
        new_value=lv.status,
        reason=lv.reason,
    )
    db.commit()
    for run_id in impacted_run_ids:
        revalidate_roster(
            db,
            run_id,
            reason=f"Approved leave for {lv.employee.full_name} ({lv.start_date} to {lv.end_date})",
        )
    lv = (
        db.query(Leave)
        .options(joinedload(Leave.employee).joinedload(Employee.pod))
        .filter(Leave.id == lv.id)
        .first()
    )
    return _serialize_leave(lv)


@router.get("/availability", response_model=list[EmployeeAvailabilityOut])
def list_availability(employee_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(EmployeeAvailability).options(joinedload(EmployeeAvailability.employee))
    if employee_id is not None:
        query = query.filter(EmployeeAvailability.employee_id == employee_id)
    rows = query.order_by(EmployeeAvailability.employee_id, EmployeeAvailability.entry_type).all()
    return [
        EmployeeAvailabilityOut(
            id=r.id,
            employee_id=r.employee_id,
            employee_name=r.employee.full_name if r.employee else "",
            employee_code=r.employee.employee_code if r.employee else "",
            entry_type=r.entry_type,
            day_of_week=r.day_of_week,
            specific_date=r.specific_date,
            is_available=r.is_available,
            reason=r.reason,
            is_active=r.is_active,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/availability", response_model=EmployeeAvailabilityOut, status_code=status.HTTP_201_CREATED)
def create_availability(
    payload: EmployeeAvailabilityCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    emp = db.query(Employee).filter(Employee.id == payload.employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    if payload.entry_type == "weekly_off" and payload.day_of_week is None:
        raise HTTPException(status_code=400, detail="day_of_week is required for weekly_off")
    if payload.entry_type != "weekly_off" and payload.specific_date is None:
        raise HTTPException(status_code=400, detail="specific_date is required for this entry_type")

    row = EmployeeAvailability(**payload.model_dump())
    db.add(row)
    db.flush()
    record_audit(
        db,
        entity_type="availability",
        entity_id=row.id,
        action="create",
        summary=f"Configured {payload.entry_type} for {emp.full_name}",
    )
    db.commit()
    db.refresh(row)
    return EmployeeAvailabilityOut(
        id=row.id,
        employee_id=row.employee_id,
        employee_name=emp.full_name,
        employee_code=emp.employee_code,
        entry_type=row.entry_type,
        day_of_week=row.day_of_week,
        specific_date=row.specific_date,
        is_available=row.is_available,
        reason=row.reason,
        is_active=row.is_active,
        created_at=row.created_at,
    )


@router.delete("/availability/{entry_id}", response_model=MessageResponse)
def delete_availability(
    entry_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    row = db.query(EmployeeAvailability).filter(EmployeeAvailability.id == entry_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Availability entry not found")
    db.delete(row)
    db.commit()
    return MessageResponse(message="Availability rule removed")


@router.get("/holidays", response_model=list[PublicHolidayOut])
def list_holidays(db: Session = Depends(get_db)):
    return db.query(PublicHoliday).order_by(PublicHoliday.holiday_date).all()


@router.post("/holidays", response_model=PublicHolidayOut, status_code=status.HTTP_201_CREATED)
def create_holiday(
    payload: PublicHolidayCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager")),
):
    if db.query(PublicHoliday).filter(PublicHoliday.holiday_date == payload.holiday_date).first():
        raise HTTPException(status_code=400, detail="Holiday already exists on that date")
    row = PublicHoliday(**payload.model_dump())
    db.add(row)
    db.flush()
    record_audit(
        db,
        entity_type="public_holiday",
        entity_id=row.id,
        action="create",
        summary=f"Added public holiday {row.name} ({row.holiday_date})",
    )
    db.commit()
    db.refresh(row)
    return row


@router.delete("/holidays/{holiday_id}", response_model=MessageResponse)
def delete_holiday(
    holiday_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager")),
):
    row = db.query(PublicHoliday).filter(PublicHoliday.id == holiday_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Public holiday not found")
    db.delete(row)
    db.commit()
    return MessageResponse(message="Public holiday deleted")
