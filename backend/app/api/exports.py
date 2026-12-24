import csv
import io
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from sqlalchemy.orm import Session, joinedload

from app.api.roster import _build_coverage_breakdown
from app.database import get_db
from app.models import Employee, RosterAssignment, RosterConflict, RosterRun

router = APIRouter(prefix="/exports", tags=["Exports"])


def _to_csv_response(headers: list[str], rows: list[list], filename: str) -> StreamingResponse:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _to_xlsx_response(headers: list[str], rows: list[list], sheet_name: str, filename: str) -> StreamingResponse:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/roster/{roster_id}")
def export_roster(
    roster_id: int,
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    view: str = Query(default="company", pattern="^(company|employee|brand|process)$"),
    pod_id: int | None = Query(default=None),
    brand_id: int | None = Query(default=None),
    process_id: int | None = Query(default=None),
    employee_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    run = (
        db.query(RosterRun)
        .options(
            joinedload(RosterRun.assignments).joinedload(RosterAssignment.employee).joinedload(Employee.pod),
            joinedload(RosterRun.assignments).joinedload(RosterAssignment.brand),
            joinedload(RosterRun.assignments).joinedload(RosterAssignment.process),
        )
        .filter(RosterRun.id == roster_id)
        .first()
    )
    if not run:
        raise HTTPException(status_code=404, detail="Roster run not found")

    if view == "process":
        breakdown = _build_coverage_breakdown(db, run)
        if brand_id is not None:
            breakdown = [b for b in breakdown if b.brand_id == brand_id]
        if process_id is not None:
            breakdown = [b for b in breakdown if b.process_id == process_id]
        headers = [
            "Brand Code",
            "Brand",
            "Process Code",
            "Process",
            "Operating Days",
            "Required Staffing Slots",
            "Actual Covered Slots",
            "Gap Slots",
            "Coverage %",
            "Coverage Status",
        ]
        rows = [
            [
                r.brand_code,
                r.brand_name,
                r.process_code,
                r.process_name,
                r.operating_days,
                r.required_slots,
                r.covered_slots,
                r.gap_slots,
                f"{r.coverage_percentage}%",
                "Adequate" if r.gap_slots == 0 else "Understaffed",
            ]
            for r in breakdown
        ]
        fname = f"roster_{run.year}_{run.month:02d}_process_coverage.{format}"
        return (
            _to_xlsx_response(headers, rows, "Process Coverage", fname)
            if format == "xlsx"
            else _to_csv_response(headers, rows, fname)
        )

    # Company / Employee / Brand schedule rows
    filtered = run.assignments
    if pod_id is not None:
        filtered = [a for a in filtered if a.employee and a.employee.pod_id == pod_id]
    if brand_id is not None:
        filtered = [a for a in filtered if a.brand_id == brand_id]
    if process_id is not None:
        filtered = [a for a in filtered if a.process_id == process_id]
    if employee_id is not None:
        filtered = [a for a in filtered if a.employee_id == employee_id]

    filtered = sorted(filtered, key=lambda x: (x.assignment_date, x.employee_id))
    headers = [
        "Date",
        "Employee Code",
        "Employee",
        "Pod",
        "Brand",
        "Process",
        "Status",
        "Hours",
        "Manual Override",
        "Notes",
    ]
    rows = [
        [
            a.assignment_date.isoformat(),
            a.employee.employee_code if a.employee else "",
            a.employee.full_name if a.employee else "",
            a.employee.pod.name if a.employee and a.employee.pod else "",
            a.brand.name if a.brand else "-",
            a.process.code if a.process else "-",
            a.shift_status,
            a.hours,
            "Yes" if a.is_manual_override else "No",
            a.notes or "",
        ]
        for a in filtered
    ]
    fname = f"roster_{run.year}_{run.month:02d}_{view}.{format}"
    return (
        _to_xlsx_response(headers, rows, f"{view.title()} Roster", fname)
        if format == "xlsx"
        else _to_csv_response(headers, rows, fname)
    )


@router.get("/conflicts/{roster_id}")
def export_conflicts(
    roster_id: int,
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    db: Session = Depends(get_db),
):
    run = db.query(RosterRun).filter(RosterRun.id == roster_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Roster run not found")

    conflicts = (
        db.query(RosterConflict)
        .options(
            joinedload(RosterConflict.brand),
            joinedload(RosterConflict.process),
            joinedload(RosterConflict.employee),
        )
        .filter(RosterConflict.roster_run_id == roster_id)
        .order_by(RosterConflict.conflict_date, RosterConflict.id)
        .all()
    )
    headers = [
        "Date",
        "Category",
        "Type",
        "Severity",
        "Blocks Publishing",
        "Brand",
        "Process",
        "Employee",
        "Required Staffing",
        "Actual Staffing",
        "Description",
        "Suggested Resolution",
        "Resolved",
    ]
    rows = [
        [
            c.conflict_date.isoformat(),
            c.category,
            c.conflict_type,
            c.severity,
            "Yes" if c.blocks_publishing else "No",
            c.brand.name if c.brand else "-",
            c.process.code if c.process else "-",
            c.employee.full_name if c.employee else "-",
            c.required_staff,
            c.assigned_staff,
            c.description,
            c.suggested_resolution or "",
            "Yes" if c.is_resolved else "No",
        ]
        for c in conflicts
    ]
    fname = f"conflicts_{run.year}_{run.month:02d}_run_{run.id}.{format}"
    return (
        _to_xlsx_response(headers, rows, "Conflicts", fname)
        if format == "xlsx"
        else _to_csv_response(headers, rows, fname)
    )
