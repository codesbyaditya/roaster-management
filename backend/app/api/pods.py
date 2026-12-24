from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Employee, Pod, User
from app.schemas import PodCreate, PodOut, PodUpdate
from app.utils.audit import record_audit
from app.utils.security import require_roles

router = APIRouter(prefix="/pods", tags=["Pods"])


def _serialize_pod(pod: Pod) -> PodOut:
    active_emps = [e for e in pod.employees if e.employment_status == "active"]
    total_hours = sum(e.workload_limit for e in active_emps)
    return PodOut(
        id=pod.id,
        name=pod.name,
        code=pod.code,
        description=pod.description,
        lead_employee_id=pod.lead_employee_id,
        is_active=pod.is_active,
        created_at=pod.created_at,
        updated_at=pod.updated_at,
        lead_employee=pod.lead_employee,
        employee_count=len(pod.employees),
        brand_count=len(pod.brands),
        total_workload_hours=total_hours,
        employees=pod.employees,
    )


@router.get("", response_model=list[PodOut])
def list_pods(db: Session = Depends(get_db)):
    pods = (
        db.query(Pod)
        .options(
            joinedload(Pod.lead_employee),
            joinedload(Pod.employees),
            joinedload(Pod.brands),
        )
        .order_by(Pod.code)
        .all()
    )
    return [_serialize_pod(p) for p in pods]


@router.get("/{pod_id}", response_model=PodOut)
def get_pod(pod_id: int, db: Session = Depends(get_db)):
    pod = (
        db.query(Pod)
        .options(
            joinedload(Pod.lead_employee),
            joinedload(Pod.employees),
            joinedload(Pod.brands),
        )
        .filter(Pod.id == pod_id)
        .first()
    )
    if not pod:
        raise HTTPException(status_code=404, detail="Pod not found")
    return _serialize_pod(pod)


@router.post("", response_model=PodOut, status_code=status.HTTP_201_CREATED)
def create_pod(
    payload: PodCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager")),
):
    if db.query(Pod).filter((Pod.name == payload.name) | (Pod.code == payload.code)).first():
        raise HTTPException(status_code=400, detail="Pod name or code already exists")

    pod = Pod(
        name=payload.name,
        code=payload.code,
        description=payload.description,
        lead_employee_id=payload.lead_employee_id,
        is_active=payload.is_active,
    )
    db.add(pod)
    db.flush()

    if payload.employee_ids:
        emps = db.query(Employee).filter(Employee.id.in_(payload.employee_ids)).all()
        for e in emps:
            e.pod_id = pod.id

    record_audit(
        db,
        entity_type="pod",
        entity_id=pod.id,
        action="create",
        summary=f"Created pod {pod.name} ({pod.code})",
    )
    db.commit()
    return get_pod(pod.id, db)


@router.put("/{pod_id}", response_model=PodOut)
def update_pod(
    pod_id: int,
    payload: PodUpdate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager")),
):
    pod = db.query(Pod).filter(Pod.id == pod_id).first()
    if not pod:
        raise HTTPException(status_code=404, detail="Pod not found")

    data = payload.model_dump(exclude_unset=True)
    emp_ids = data.pop("employee_ids", None)

    if "lead_employee_id" in data and data["lead_employee_id"] is not None:
        lead = db.query(Employee).filter(Employee.id == data["lead_employee_id"]).first()
        if not lead:
            raise HTTPException(status_code=404, detail="Lead employee not found")
        if lead.pod_id is None:
            lead.pod_id = pod.id

    for key, val in data.items():
        setattr(pod, key, val)

    if emp_ids is not None:
        target_set = set(emp_ids)
        current_emps = db.query(Employee).filter(Employee.pod_id == pod.id).all()
        for e in current_emps:
            if e.id not in target_set:
                e.pod_id = None
        if target_set:
            new_emps = db.query(Employee).filter(Employee.id.in_(target_set)).all()
            for e in new_emps:
                e.pod_id = pod.id

    record_audit(
        db,
        entity_type="pod",
        entity_id=pod.id,
        action="update",
        summary=f"Updated pod {pod.name}",
    )
    db.commit()
    return get_pod(pod.id, db)
