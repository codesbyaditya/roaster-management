from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Assignment, BrandProcess, Employee, Pod, Process, User
from app.schemas import (
    EmployeeAssignmentSummary,
    EmployeeCreate,
    EmployeeOut,
    EmployeeUpdate,
    MessageResponse,
)
from app.utils.audit import record_audit
from app.utils.security import require_roles

router = APIRouter(prefix="/employees", tags=["Employees"])


def _serialize_employee(emp: Employee, lead_pod_ids: set[int]) -> EmployeeOut:
    active_assignments: list[EmployeeAssignmentSummary] = []
    brand_ids = set()
    for a in emp.assignments:
        if a.is_active and a.brand and a.process:
            brand_ids.add(a.brand_id)
            active_assignments.append(
                EmployeeAssignmentSummary(
                    id=a.id,
                    brand_id=a.brand_id,
                    brand_name=a.brand.name,
                    process_id=a.process_id,
                    process_name=a.process.name,
                    process_code=a.process.code,
                    assignment_role=a.assignment_role,
                    allocation_percentage=a.allocation_percentage,
                    is_active=a.is_active,
                )
            )
    return EmployeeOut(
        id=emp.id,
        employee_code=emp.employee_code,
        full_name=emp.full_name,
        email=emp.email,
        phone=emp.phone,
        designation=emp.designation,
        pod_id=emp.pod_id,
        joining_date=emp.joining_date,
        employment_status=emp.employment_status,
        workload_limit=emp.workload_limit,
        max_consecutive_days=emp.max_consecutive_days,
        weekly_off_preference=emp.weekly_off_preference,
        created_at=emp.created_at,
        updated_at=emp.updated_at,
        pod=emp.pod,
        eligible_processes=emp.eligible_processes,
        active_assignments=active_assignments,
        assigned_brand_count=len(brand_ids),
        is_pod_lead=emp.id in lead_pod_ids,
    )


@router.get("", response_model=list[EmployeeOut])
def list_employees(
    search: str | None = Query(default=None),
    pod_id: int | None = Query(default=None),
    brand_id: int | None = Query(default=None),
    process_id: int | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    query = db.query(Employee).options(
        joinedload(Employee.pod),
        joinedload(Employee.eligible_processes),
        joinedload(Employee.assignments).joinedload(Assignment.brand),
        joinedload(Employee.assignments).joinedload(Assignment.process),
    )

    if pod_id is not None:
        query = query.filter(Employee.pod_id == pod_id)
    if status_filter:
        query = query.filter(Employee.employment_status == status_filter)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            (Employee.full_name.ilike(term))
            | (Employee.employee_code.ilike(term))
            | (Employee.email.ilike(term))
            | (Employee.designation.ilike(term))
        )
    if brand_id is not None:
        query = query.filter(
            Employee.assignments.any(
                (Assignment.brand_id == brand_id) & (Assignment.is_active.is_(True))
            )
        )
    if process_id is not None:
        query = query.filter(
            Employee.eligible_processes.any(Process.id == process_id)
            | Employee.assignments.any(
                (Assignment.process_id == process_id) & (Assignment.is_active.is_(True))
            )
        )

    employees = query.order_by(Employee.employee_code).all()
    lead_ids = {p.lead_employee_id for p in db.query(Pod.lead_employee_id).all() if p.lead_employee_id}
    return [_serialize_employee(e, lead_ids) for e in employees]


@router.get("/{employee_id}", response_model=EmployeeOut)
def get_employee(employee_id: int, db: Session = Depends(get_db)):
    emp = (
        db.query(Employee)
        .options(
            joinedload(Employee.pod),
            joinedload(Employee.eligible_processes),
            joinedload(Employee.assignments).joinedload(Assignment.brand),
            joinedload(Employee.assignments).joinedload(Assignment.process),
        )
        .filter(Employee.id == employee_id)
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    lead_ids = {p.lead_employee_id for p in db.query(Pod.lead_employee_id).all() if p.lead_employee_id}
    return _serialize_employee(emp, lead_ids)


@router.post("", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager")),
):
    existing = (
        db.query(Employee)
        .filter(
            (Employee.employee_code == payload.employee_code)
            | (Employee.email == payload.email)
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=400, detail="Employee code or email already exists"
        )
    if payload.pod_id is not None and not db.query(Pod).filter(Pod.id == payload.pod_id).first():
        raise HTTPException(status_code=404, detail="Pod not found")

    procs = (
        db.query(Process).filter(Process.id.in_(payload.eligible_process_ids)).all()
        if payload.eligible_process_ids
        else []
    )
    emp = Employee(
        employee_code=payload.employee_code,
        full_name=payload.full_name,
        email=payload.email,
        phone=payload.phone,
        designation=payload.designation,
        pod_id=payload.pod_id,
        joining_date=payload.joining_date,
        employment_status=payload.employment_status,
        workload_limit=payload.workload_limit,
        max_consecutive_days=payload.max_consecutive_days,
        weekly_off_preference=payload.weekly_off_preference.lower(),
        eligible_processes=procs,
    )
    db.add(emp)
    db.flush()
    record_audit(
        db,
        entity_type="employee",
        entity_id=emp.id,
        action="create",
        summary=f"Added employee {emp.employee_code} ({emp.full_name})",
    )
    db.commit()
    return get_employee(emp.id, db)


@router.put("/{employee_id}", response_model=EmployeeOut)
def update_employee(
    employee_id: int,
    payload: EmployeeUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager")),
):
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    data = payload.model_dump(exclude_unset=True)
    elig_ids = data.pop("eligible_process_ids", None)

    if "pod_id" in data and data["pod_id"] is not None:
        if not db.query(Pod).filter(Pod.id == data["pod_id"]).first():
            raise HTTPException(status_code=404, detail="Pod not found")

    for key, val in data.items():
        if key == "weekly_off_preference" and val is not None:
            val = val.lower()
        setattr(emp, key, val)

    if elig_ids is not None:
        emp.eligible_processes = (
            db.query(Process).filter(Process.id.in_(elig_ids)).all() if elig_ids else []
        )

    record_audit(
        db,
        entity_type="employee",
        entity_id=emp.id,
        action="update",
        summary=f"Updated employee {emp.employee_code} ({emp.full_name})",
    )
    db.commit()
    return get_employee(emp.id, db)


@router.delete("/{employee_id}", response_model=MessageResponse)
def deactivate_or_delete_employee(
    employee_id: int,
    hard: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("operations_manager")),
):
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    if hard:
        code, name = emp.employee_code, emp.full_name
        db.delete(emp)
        record_audit(
            db,
            entity_type="employee",
            entity_id=employee_id,
            action="delete",
            summary=f"Deleted employee {code} ({name})",
        )
        db.commit()
        return MessageResponse(message=f"Employee {code} deleted")

    emp.employment_status = "inactive"
    record_audit(
        db,
        entity_type="employee",
        entity_id=emp.id,
        action="deactivate",
        summary=f"Deactivated employee {emp.employee_code} ({emp.full_name})",
    )
    db.commit()
    return MessageResponse(message=f"Employee {emp.employee_code} deactivated")
