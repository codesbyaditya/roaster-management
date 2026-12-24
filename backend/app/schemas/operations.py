from datetime import date, datetime
from pydantic import BaseModel, Field

from app.schemas.organization import EmployeeMini, PodMini


class ProcessBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    code: str = Field(..., min_length=2, max_length=32)
    description: str | None = None
    is_active: bool = True


class ProcessCreate(ProcessBase):
    pass


class ProcessUpdate(BaseModel):
    name: str | None = None
    code: str | None = None
    description: str | None = None
    is_active: bool | None = None


class ProcessOut(ProcessBase):
    id: int
    created_at: datetime
    brand_count: int = 0
    eligible_employee_count: int = 0

    model_config = {"from_attributes": True}


class WorkingRuleBase(BaseModel):
    operating_mode: str = Field(
        default="daily_except_holidays",
        pattern="^(365_days|daily_except_holidays|mon_sat_no_holidays|mon_fri_no_holidays|custom)$",
    )
    works_mon: bool = True
    works_tue: bool = True
    works_wed: bool = True
    works_thu: bool = True
    works_fri: bool = True
    works_sat: bool = True
    works_sun: bool = True
    sunday_policy: str = Field(default="working", pattern="^(working|off|reduced)$")
    public_holiday_policy: str = Field(default="off", pattern="^(working|off|optional)$")
    min_staffing: int = Field(default=1, ge=1, le=50)
    max_staffing: int = Field(default=2, ge=1, le=50)
    sunday_min_staffing: int | None = Field(default=None, ge=1, le=50)
    weekday_staffing_overrides: str | None = None
    required_working_hours: float = Field(default=8.0, ge=1.0, le=24.0)
    shift_window: str = Field(default="09:00-18:00", max_length=50)


class WorkingRuleUpdate(WorkingRuleBase):
    pass


class WorkingRuleOut(WorkingRuleBase):
    id: int
    brand_process_id: int
    updated_at: datetime

    model_config = {"from_attributes": True}


class BrandProcessCreate(BaseModel):
    process_id: int
    is_active: bool = True
    notes: str | None = None
    working_rule: WorkingRuleBase | None = None


class BrandProcessOut(BaseModel):
    id: int
    brand_id: int
    process_id: int
    process_name: str
    process_code: str
    is_active: bool
    notes: str | None = None
    working_rule: WorkingRuleOut | None = None
    assigned_employees: list[EmployeeMini] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class BrandBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    code: str = Field(..., min_length=2, max_length=32)
    client_name: str = Field(..., min_length=2, max_length=150)
    description: str | None = None
    pod_id: int | None = None
    operational_status: str = Field(
        default="active", pattern="^(active|paused|onboarding|inactive)$"
    )


class BrandCreate(BrandBase):
    processes: list[BrandProcessCreate] = Field(default_factory=list)


class BrandUpdate(BaseModel):
    name: str | None = None
    code: str | None = None
    client_name: str | None = None
    description: str | None = None
    pod_id: int | None = None
    operational_status: str | None = Field(
        default=None, pattern="^(active|paused|onboarding|inactive)$"
    )


class BrandOut(BrandBase):
    id: int
    created_at: datetime
    updated_at: datetime
    pod: PodMini | None = None
    brand_processes: list[BrandProcessOut] = Field(default_factory=list)
    assigned_employee_count: int = 0
    is_single_resource: bool = False

    model_config = {"from_attributes": True}


class AssignmentBase(BaseModel):
    employee_id: int
    brand_id: int
    process_id: int
    assignment_role: str = Field(default="primary", pattern="^(primary|backup|shared)$")
    allocation_percentage: int = Field(default=100, ge=10, le=100)
    is_active: bool = True
    effective_from: date | None = None
    effective_to: date | None = None
    notes: str | None = None


class AssignmentCreate(AssignmentBase):
    pass


class AssignmentUpdate(BaseModel):
    assignment_role: str | None = Field(default=None, pattern="^(primary|backup|shared)$")
    allocation_percentage: int | None = Field(default=None, ge=10, le=100)
    is_active: bool | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    notes: str | None = None


class AssignmentOut(BaseModel):
    id: int
    employee_id: int
    employee_code: str
    employee_name: str
    pod_name: str | None = None
    brand_id: int
    brand_name: str
    brand_code: str
    process_id: int
    process_name: str
    process_code: str
    brand_process_id: int
    assignment_role: str
    allocation_percentage: int
    is_active: bool
    effective_from: date | None = None
    effective_to: date | None = None
    notes: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
