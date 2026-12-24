from datetime import date, datetime
from pydantic import BaseModel, Field


class EmployeeAvailabilityCreate(BaseModel):
    employee_id: int
    entry_type: str = Field(
        default="weekly_off",
        pattern="^(weekly_off|comp_off|temporary_unavailability)$",
    )
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    specific_date: date | None = None
    is_available: bool = False
    reason: str | None = None
    is_active: bool = True


class EmployeeAvailabilityOut(BaseModel):
    id: int
    employee_id: int
    employee_name: str
    employee_code: str
    entry_type: str
    day_of_week: int | None
    specific_date: date | None
    is_available: bool
    reason: str | None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class LeaveCreate(BaseModel):
    employee_id: int
    leave_type: str = Field(
        default="planned",
        pattern="^(planned|sick|casual|comp_off|temporary_unavailability)$",
    )
    start_date: date
    end_date: date
    reason: str | None = None
    status: str = Field(default="pending", pattern="^(pending|approved|rejected|cancelled)$")


class LeaveUpdate(BaseModel):
    leave_type: str | None = Field(
        default=None,
        pattern="^(planned|sick|casual|comp_off|temporary_unavailability)$",
    )
    start_date: date | None = None
    end_date: date | None = None
    status: str | None = Field(default=None, pattern="^(pending|approved|rejected|cancelled)$")
    reason: str | None = None
    reviewed_by: str | None = None


class LeaveOut(BaseModel):
    id: int
    employee_id: int
    employee_code: str
    employee_name: str
    pod_name: str | None = None
    leave_type: str
    start_date: date
    end_date: date
    status: str
    reason: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PublicHolidayCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    holiday_date: date
    holiday_type: str = Field(default="national", pattern="^(national|regional|company)$")
    description: str | None = None
    is_active: bool = True


class PublicHolidayOut(PublicHolidayCreate):
    id: int
    created_at: datetime

    model_config = {"from_attributes": True}


class RosterGenerateRequest(BaseModel):
    month: int = Field(..., ge=1, le=12)
    year: int = Field(..., ge=2024, le=2035)
    scope_type: str = Field(default="company", pattern="^(company|pod)$")
    pod_id: int | None = None
    name: str | None = None
    strategy: str = Field(
        default="max_coverage",
        pattern="^(max_coverage|weekly_off_fairness|balanced_preferences)$",
    )
    prefer_ortools: bool = True


class RosterCompareRequest(BaseModel):
    month: int = Field(..., ge=1, le=12)
    year: int = Field(..., ge=2024, le=2035)
    scope_type: str = Field(default="company", pattern="^(company|pod)$")
    pod_id: int | None = None


class RosterRejectRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)
    actor: str = Field(default="Pod Lead")


class RosterApprovalRequest(BaseModel):
    actor: str = Field(default="Operations Manager")
    notes: str | None = None


class ApplyBackupRequest(BaseModel):
    conflict_id: int | None = None
    assignment_date: date
    brand_process_id: int
    employee_id: int
    replace_assignment_id: int | None = None
    reason: str = Field(default="Manager-confirmed backup allocation")


class RosterAssignmentUpdate(BaseModel):
    shift_status: str | None = Field(
        default=None,
        pattern="^(working|weekly_off|leave|comp_off|holiday_off|unavailable|not_required)$",
    )
    employee_id: int | None = None
    hours: float | None = Field(default=None, ge=0.0, le=24.0)
    notes: str | None = None


class RosterAssignmentOut(BaseModel):
    id: int
    roster_run_id: int
    assignment_date: date
    employee_id: int
    employee_code: str
    employee_name: str
    pod_id: int | None = None
    pod_name: str | None = None
    brand_id: int | None = None
    brand_name: str | None = None
    process_id: int | None = None
    process_code: str | None = None
    process_name: str | None = None
    brand_process_id: int | None = None
    shift_status: str
    hours: float
    is_manual_override: bool
    notes: str | None = None


class RosterConflictOut(BaseModel):
    id: int
    roster_run_id: int
    conflict_date: date
    brand_id: int | None = None
    brand_name: str | None = None
    process_id: int | None = None
    process_code: str | None = None
    process_name: str | None = None
    brand_process_id: int | None = None
    employee_id: int | None = None
    employee_name: str | None = None
    conflict_type: str
    category: str
    severity: str
    blocks_publishing: bool
    required_staff: int
    assigned_staff: int
    description: str
    ai_explanation: str | None = None
    suggested_resolution: str | None = None
    is_resolved: bool


class BrandProcessCoverageRow(BaseModel):
    brand_id: int
    brand_name: str
    brand_code: str
    process_id: int
    process_code: str
    process_name: str
    brand_process_id: int
    operating_days: int
    required_slots: int
    covered_slots: int
    gap_slots: int
    coverage_percentage: float


class RosterRunSummaryOut(BaseModel):
    id: int
    name: str
    month: int
    year: int
    scope_type: str
    pod_id: int | None = None
    pod_name: str | None = None
    status: str
    strategy: str
    version: int
    total_required_slots: int
    total_covered_slots: int
    coverage_percentage: float
    conflict_count: int
    gap_count: int
    blocking_conflict_count: int = 0
    engine_used: str
    generated_by: str
    submitted_by: str | None = None
    approved_by: str | None = None
    rejection_reason: str | None = None
    validated_at: datetime | None = None
    published_at: datetime | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class BackupCandidateOut(BaseModel):
    employee_id: int
    employee_code: str
    employee_name: str
    pod_id: int | None = None
    pod_name: str | None = None
    same_pod: bool
    already_assigned_to_brand: bool
    score: int
    is_available: bool
    would_cause_conflict: bool
    existing_brands_on_date: list[str] = Field(default_factory=list)
    monthly_working_days: int
    weekly_working_days: int
    max_weekly_days: int
    reasons: list[str] = Field(default_factory=list)
    impact_summary: str


class PlanComparisonOut(BaseModel):
    strategy: str
    label: str
    description: str
    coverage_percentage: float
    total_required_slots: int
    total_covered_slots: int
    critical_conflicts: int
    other_conflicts: int
    preference_violations: int
    weekly_off_spread: int
    avg_working_days: float
    validation_status: str
    eligible_for_approval: bool
    fairness_summary: list[dict]


class RosterRunDetailOut(RosterRunSummaryOut):
    assignments: list[RosterAssignmentOut] = Field(default_factory=list)
    conflicts: list[RosterConflictOut] = Field(default_factory=list)
    coverage_breakdown: list[BrandProcessCoverageRow] = Field(default_factory=list)
    fairness_summary: list[dict] = Field(default_factory=list)


class DashboardSummaryOut(BaseModel):
    total_employees: int
    active_employees: int
    active_brands: int
    total_brands: int
    total_processes: int
    total_pods: int
    employees_working_today: int
    employees_on_leave_today: int
    weekly_offs_today: int
    employees_unavailable_today: int = 0
    pending_leave_requests: int = 0
    brands_insufficient_staffing: int = 0
    latest_roster_status: str | None = None
    coverage_percentage: float
    unresolved_coverage_gaps: int
    critical_conflicts_count: int = 0
    latest_roster_id: int | None = None
    latest_roster_name: str | None = None
    brand_coverage_chart: list[dict]
    pod_distribution: list[dict]
    upcoming_leaves: list[LeaveOut]
    recent_activity: list[dict]
    critical_warnings: list[dict]
