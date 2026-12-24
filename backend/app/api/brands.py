from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Assignment, Brand, BrandProcess, Pod, Process, RosterRun, User, WorkingRule
from app.scheduling import revalidate_roster
from app.schemas import (
    BrandCreate,
    BrandOut,
    BrandProcessCreate,
    BrandProcessOut,
    BrandUpdate,
    WorkingRuleOut,
    WorkingRuleUpdate,
)
from app.utils.audit import record_audit
from app.utils.notifications import create_notification
from app.utils.security import require_roles

router = APIRouter(tags=["Brands"])


def _serialize_brand(brand: Brand) -> BrandOut:
    bp_outs: list[BrandProcessOut] = []
    unique_emp_ids = set()
    for bp in brand.brand_processes:
        assigned_emps = []
        seen_bp_emps = set()
        for a in bp.assignments:
            if a.is_active and a.employee and a.employee.id not in seen_bp_emps:
                seen_bp_emps.add(a.employee.id)
                unique_emp_ids.add(a.employee.id)
                assigned_emps.append(a.employee)
        bp_outs.append(
            BrandProcessOut(
                id=bp.id,
                brand_id=bp.brand_id,
                process_id=bp.process_id,
                process_name=bp.process.name if bp.process else "",
                process_code=bp.process.code if bp.process else "",
                is_active=bp.is_active,
                notes=bp.notes,
                working_rule=bp.working_rule,
                assigned_employees=assigned_emps,
            )
        )
    return BrandOut(
        id=brand.id,
        name=brand.name,
        code=brand.code,
        client_name=brand.client_name,
        description=brand.description,
        pod_id=brand.pod_id,
        operational_status=brand.operational_status,
        created_at=brand.created_at,
        updated_at=brand.updated_at,
        pod=brand.pod,
        brand_processes=bp_outs,
        assigned_employee_count=len(unique_emp_ids),
        is_single_resource=len(unique_emp_ids) <= 1,
    )


@router.get("/brands", response_model=list[BrandOut])
def list_brands(pod_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(Brand).options(
        joinedload(Brand.pod),
        joinedload(Brand.brand_processes).joinedload(BrandProcess.process),
        joinedload(Brand.brand_processes).joinedload(BrandProcess.working_rule),
        joinedload(Brand.brand_processes).joinedload(BrandProcess.assignments).joinedload(Assignment.employee),
    )
    if pod_id is not None:
        query = query.filter(Brand.pod_id == pod_id)
    brands = query.order_by(Brand.name).all()
    return [_serialize_brand(b) for b in brands]


@router.get("/brands/{brand_id}", response_model=BrandOut)
def get_brand(brand_id: int, db: Session = Depends(get_db)):
    brand = (
        db.query(Brand)
        .options(
            joinedload(Brand.pod),
            joinedload(Brand.brand_processes).joinedload(BrandProcess.process),
            joinedload(Brand.brand_processes).joinedload(BrandProcess.working_rule),
            joinedload(Brand.brand_processes).joinedload(BrandProcess.assignments).joinedload(Assignment.employee),
        )
        .filter(Brand.id == brand_id)
        .first()
    )
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")
    return _serialize_brand(brand)


@router.post("/brands", response_model=BrandOut, status_code=status.HTTP_201_CREATED)
def create_brand(
    payload: BrandCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager")),
):
    if db.query(Brand).filter((Brand.name == payload.name) | (Brand.code == payload.code)).first():
        raise HTTPException(status_code=400, detail="Brand name or code already exists")
    if payload.pod_id is not None and not db.query(Pod).filter(Pod.id == payload.pod_id).first():
        raise HTTPException(status_code=404, detail="Pod not found")

    brand = Brand(
        name=payload.name,
        code=payload.code,
        client_name=payload.client_name,
        description=payload.description,
        pod_id=payload.pod_id,
        operational_status=payload.operational_status,
    )
    db.add(brand)
    db.flush()

    for bp_item in payload.processes:
        proc = db.query(Process).filter(Process.id == bp_item.process_id).first()
        if not proc:
            raise HTTPException(status_code=404, detail=f"Process {bp_item.process_id} not found")
        bp = BrandProcess(
            brand_id=brand.id,
            process_id=proc.id,
            is_active=bp_item.is_active,
            notes=bp_item.notes,
        )
        db.add(bp)
        db.flush()
        wr_data = bp_item.working_rule.model_dump() if bp_item.working_rule else {}
        db.add(WorkingRule(brand_process_id=bp.id, **wr_data))

    record_audit(
        db,
        entity_type="brand",
        entity_id=brand.id,
        action="create",
        summary=f"Created brand {brand.name} ({brand.code})",
    )
    db.commit()
    return get_brand(brand.id, db)


@router.put("/brands/{brand_id}", response_model=BrandOut)
def update_brand(
    brand_id: int,
    payload: BrandUpdate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager")),
):
    brand = db.query(Brand).filter(Brand.id == brand_id).first()
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")

    data = payload.model_dump(exclude_unset=True)
    if "pod_id" in data and data["pod_id"] is not None:
        if not db.query(Pod).filter(Pod.id == data["pod_id"]).first():
            raise HTTPException(status_code=404, detail="Pod not found")

    for k, v in data.items():
        setattr(brand, k, v)

    record_audit(
        db,
        entity_type="brand",
        entity_id=brand.id,
        action="update",
        summary=f"Updated brand {brand.name}",
    )
    db.commit()
    return get_brand(brand.id, db)


@router.post("/brands/{brand_id}/processes", response_model=BrandOut, status_code=status.HTTP_201_CREATED)
def add_process_to_brand(
    brand_id: int,
    payload: BrandProcessCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager")),
):
    brand = db.query(Brand).filter(Brand.id == brand_id).first()
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")
    proc = db.query(Process).filter(Process.id == payload.process_id).first()
    if not proc:
        raise HTTPException(status_code=404, detail="Process not found")
    existing = (
        db.query(BrandProcess)
        .filter(BrandProcess.brand_id == brand_id, BrandProcess.process_id == payload.process_id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="Process already attached to brand")

    bp = BrandProcess(
        brand_id=brand.id,
        process_id=proc.id,
        is_active=payload.is_active,
        notes=payload.notes,
    )
    db.add(bp)
    db.flush()
    wr_data = payload.working_rule.model_dump() if payload.working_rule else {}
    db.add(WorkingRule(brand_process_id=bp.id, **wr_data))

    record_audit(
        db,
        entity_type="brand_process",
        entity_id=bp.id,
        action="create",
        summary=f"Enabled {proc.code} on {brand.name}",
    )
    db.commit()
    return get_brand(brand.id, db)


@router.put("/brand-processes/{bp_id}/working-rule", response_model=WorkingRuleOut)
def update_working_rule(
    bp_id: int,
    payload: WorkingRuleUpdate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operations_manager")),
):
    bp = (
        db.query(BrandProcess)
        .options(joinedload(BrandProcess.brand), joinedload(BrandProcess.process))
        .filter(BrandProcess.id == bp_id)
        .first()
    )
    if not bp:
        raise HTTPException(status_code=404, detail="Brand-process combination not found")
    if payload.max_staffing < payload.min_staffing:
        raise HTTPException(
            status_code=400, detail="max_staffing must be >= min_staffing"
        )

    rule = db.query(WorkingRule).filter(WorkingRule.brand_process_id == bp_id).first()
    prev_summary = (
        f"mode={rule.operating_mode}, min={rule.min_staffing}, sun={rule.sunday_policy}, hol={rule.public_holiday_policy}"
        if rule
        else "None"
    )
    if not rule:
        rule = WorkingRule(brand_process_id=bp_id, **payload.model_dump())
        db.add(rule)
    else:
        for k, v in payload.model_dump().items():
            setattr(rule, k, v)

    record_audit(
        db,
        entity_type="working_rule",
        entity_id=bp_id,
        action="update",
        summary=f"Updated working rule for {bp.brand.name} - {bp.process.code}",
        previous_value=prev_summary,
        new_value=f"mode={payload.operating_mode}, min={payload.min_staffing}, sun={payload.sunday_policy}, hol={payload.public_holiday_policy}",
    )
    active_runs = db.query(RosterRun).filter(RosterRun.status != "archived").all()
    if active_runs:
        create_notification(
            db,
            title=f"Working Rule Changed: {bp.brand.name} ({bp.process.code})",
            message=f"Operating rules updated (min staffing={payload.min_staffing}, mode={payload.operating_mode}). Active rosters revalidated.",
            category="roster",
            severity="warning",
            entity_type="brand_process",
            entity_id=bp_id,
        )
    db.commit()
    for r in active_runs:
        revalidate_roster(
            db,
            r.id,
            reason=f"Working rule updated for {bp.brand.name} ({bp.process.code})",
        )
    db.refresh(rule)
    return rule
