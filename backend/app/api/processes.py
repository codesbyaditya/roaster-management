from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Process, User
from app.schemas import ProcessCreate, ProcessOut, ProcessUpdate
from app.utils.audit import record_audit
from app.utils.security import require_roles

router = APIRouter(prefix="/processes", tags=["Processes"])


def _serialize_process(proc: Process) -> ProcessOut:
    return ProcessOut(
        id=proc.id,
        name=proc.name,
        code=proc.code,
        description=proc.description,
        is_active=proc.is_active,
        created_at=proc.created_at,
        brand_count=len({bp.brand_id for bp in proc.brand_processes if bp.is_active}),
        eligible_employee_count=len(
            [e for e in proc.eligible_employees if e.employment_status == "active"]
        ),
    )


@router.get("", response_model=list[ProcessOut])
def list_processes(db: Session = Depends(get_db)):
    procs = (
        db.query(Process)
        .options(
            joinedload(Process.brand_processes),
            joinedload(Process.eligible_employees),
        )
        .order_by(Process.id)
        .all()
    )
    return [_serialize_process(p) for p in procs]


@router.post("", response_model=ProcessOut, status_code=status.HTTP_201_CREATED)
def create_process(
    payload: ProcessCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager")),
):
    if (
        db.query(Process)
        .filter((Process.name == payload.name) | (Process.code == payload.code.upper()))
        .first()
    ):
        raise HTTPException(status_code=400, detail="Process name or code already exists")

    proc = Process(
        name=payload.name,
        code=payload.code.upper(),
        description=payload.description,
        is_active=payload.is_active,
    )
    db.add(proc)
    db.flush()
    record_audit(
        db,
        entity_type="process",
        entity_id=proc.id,
        action="create",
        summary=f"Created process {proc.name} ({proc.code})",
    )
    db.commit()
    db.refresh(proc)
    return _serialize_process(proc)


@router.put("/{process_id}", response_model=ProcessOut)
def update_process(
    process_id: int,
    payload: ProcessUpdate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager")),
):
    proc = db.query(Process).filter(Process.id == process_id).first()
    if not proc:
        raise HTTPException(status_code=404, detail="Process not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        if k == "code" and v:
            v = v.upper()
        setattr(proc, k, v)
    record_audit(
        db,
        entity_type="process",
        entity_id=proc.id,
        action="update",
        summary=f"Updated process {proc.name}",
    )
    db.commit()
    db.refresh(proc)
    return _serialize_process(proc)
