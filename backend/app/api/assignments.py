from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Assignment, Brand, BrandProcess, Employee, Process, User, WorkingRule
from app.schemas import AssignmentCreate, AssignmentOut, AssignmentUpdate, MessageResponse
from app.utils.audit import record_audit
from app.utils.security import require_roles

router = APIRouter(prefix="/assignments", tags=["Assignments"])


def _serialize_assignment(a: Assignment) -> AssignmentOut:
    return AssignmentOut(
        id=a.id,
        employee_id=a.employee_id,
        employee_code=a.employee.employee_code if a.employee else "",
        employee_name=a.employee.full_name if a.employee else "",
        pod_name=a.employee.pod.name if a.employee and a.employee.pod else None,
        brand_id=a.brand_id,
        brand_name=a.brand.name if a.brand else "",
        brand_code=a.brand.code if a.brand else "",
        process_id=a.process_id,
        process_name=a.process.name if a.process else "",
        process_code=a.process.code if a.process else "",
        brand_process_id=a.brand_process_id,
        assignment_role=a.assignment_role,
        allocation_percentage=a.allocation_percentage,
        is_active=a.is_active,
        effective_from=a.effective_from,
        effective_to=a.effective_to,
        notes=a.notes,
        created_at=a.created_at,
    )


@router.get("", response_model=list[AssignmentOut])
def list_assignments(
    employee_id: int | None = Query(default=None),
    brand_id: int | None = Query(default=None),
    process_id: int | None = Query(default=None),
    active_only: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    query = db.query(Assignment).options(
        joinedload(Assignment.employee).joinedload(Employee.pod),
        joinedload(Assignment.brand),
        joinedload(Assignment.process),
    )
    if employee_id is not None:
        query = query.filter(Assignment.employee_id == employee_id)
    if brand_id is not None:
        query = query.filter(Assignment.brand_id == brand_id)
    if process_id is not None:
        query = query.filter(Assignment.process_id == process_id)
    if active_only:
        query = query.filter(Assignment.is_active.is_(True))

    rows = query.order_by(Assignment.brand_id, Assignment.process_id, Assignment.employee_id).all()
    return [_serialize_assignment(r) for r in rows]


@router.post("", response_model=AssignmentOut, status_code=status.HTTP_201_CREATED)
def create_assignment(
    payload: AssignmentCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    emp = (
        db.query(Employee)
        .options(joinedload(Employee.eligible_processes))
        .filter(Employee.id == payload.employee_id)
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    brand = db.query(Brand).filter(Brand.id == payload.brand_id).first()
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")
    proc = db.query(Process).filter(Process.id == payload.process_id).first()
    if not proc:
        raise HTTPException(status_code=404, detail="Process not found")

    if proc.id not in {p.id for p in emp.eligible_processes}:
        raise HTTPException(
            status_code=400,
            detail=f"{emp.full_name} is not eligible for process {proc.code}. Add eligibility first.",
        )

    bp = (
        db.query(BrandProcess)
        .filter(BrandProcess.brand_id == brand.id, BrandProcess.process_id == proc.id)
        .first()
    )
    if not bp:
        bp = BrandProcess(brand_id=brand.id, process_id=proc.id, is_active=True)
        db.add(bp)
        db.flush()
        db.add(WorkingRule(brand_process_id=bp.id))

    existing = (
        db.query(Assignment)
        .filter(Assignment.employee_id == emp.id, Assignment.brand_process_id == bp.id)
        .first()
    )
    if existing:
        existing.assignment_role = payload.assignment_role
        existing.allocation_percentage = payload.allocation_percentage
        existing.is_active = payload.is_active
        existing.effective_from = payload.effective_from
        existing.effective_to = payload.effective_to
        existing.notes = payload.notes
        db.commit()
        return _get_assignment_out(existing.id, db)

    row = Assignment(
        employee_id=emp.id,
        brand_id=brand.id,
        process_id=proc.id,
        brand_process_id=bp.id,
        assignment_role=payload.assignment_role,
        allocation_percentage=payload.allocation_percentage,
        is_active=payload.is_active,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        notes=payload.notes,
    )
    db.add(row)
    db.flush()
    record_audit(
        db,
        entity_type="assignment",
        entity_id=row.id,
        action="create",
        summary=f"Assigned {emp.full_name} to {brand.name} ({proc.code}) as {payload.assignment_role}",
    )
    db.commit()
    return _get_assignment_out(row.id, db)


def _get_assignment_out(assignment_id: int, db: Session) -> AssignmentOut:
    row = (
        db.query(Assignment)
        .options(
            joinedload(Assignment.employee).joinedload(Employee.pod),
            joinedload(Assignment.brand),
            joinedload(Assignment.process),
        )
        .filter(Assignment.id == assignment_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Assignment not found")
    return _serialize_assignment(row)


@router.put("/{assignment_id}", response_model=AssignmentOut)
def update_assignment(
    assignment_id: int,
    payload: AssignmentUpdate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    row = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Assignment not found")

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)

    record_audit(
        db,
        entity_type="assignment",
        entity_id=row.id,
        action="update",
        summary=f"Updated assignment #{row.id}",
    )
    db.commit()
    return _get_assignment_out(row.id, db)


@router.delete("/{assignment_id}", response_model=MessageResponse)
def delete_assignment(
    assignment_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager", "pod_lead")),
):
    row = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Assignment not found")
    db.delete(row)
    record_audit(
        db,
        entity_type="assignment",
        entity_id=assignment_id,
        action="delete",
        summary=f"Removed assignment #{assignment_id}",
    )
    db.commit()
    return MessageResponse(message="Assignment removed")
