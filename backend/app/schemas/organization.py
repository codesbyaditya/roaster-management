from datetime import date, datetime
from pydantic import BaseModel, EmailStr, Field


class ProcessMini(BaseModel):
    id: int
    name: str
    code: str

    model_config = {"from_attributes": True}


class PodMini(BaseModel):
    id: int
    name: str
    code: str

    model_config = {"from_attributes": True}


class EmployeeMini(BaseModel):
    id: int
    employee_code: str
    full_name: str
    designation: str
    employment_status: str

    model_config = {"from_attributes": True}


class PodBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    code: str = Field(..., min_length=2, max_length=32)
    description: str | None = None
    lead_employee_id: int | None = None
    is_active: bool = True


class PodCreate(PodBase):
    employee_ids: list[int] = Field(default_factory=list)


class PodUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    code: str | None = Field(default=None, min_length=2, max_length=32)
    description: str | None = None
    lead_employee_id: int | None = None
    is_active: bool | None = None
    employee_ids: list[int] | None = None


class PodOut(PodBase):
    id: int
    created_at: datetime
    updated_at: datetime
    lead_employee: EmployeeMini | None = None
    employee_count: int = 0
    brand_count: int = 0
    total_workload_hours: int = 0
    employees: list[EmployeeMini] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class EmployeeBase(BaseModel):
    employee_code: str = Field(..., min_length=2, max_length=32)
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    phone: str | None = None
    designation: str = Field(..., min_length=2, max_length=100)
    pod_id: int | None = None
    joining_date: date
    employment_status: str = Field(default="active", pattern="^(active|inactive|on_notice)$")
    workload_limit: int = Field(default=48, ge=8, le=84)
    max_consecutive_days: int = Field(default=6, ge=1, le=14)
    weekly_off_preference: str = Field(default="sunday")


class EmployeeCreate(EmployeeBase):
    eligible_process_ids: list[int] = Field(default_factory=list)


class EmployeeUpdate(BaseModel):
    employee_code: str | None = None
    full_name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    designation: str | None = None
    pod_id: int | None = None
    joining_date: date | None = None
    employment_status: str | None = Field(default=None, pattern="^(active|inactive|on_notice)$")
    workload_limit: int | None = Field(default=None, ge=8, le=84)
    max_consecutive_days: int | None = Field(default=None, ge=1, le=14)
    weekly_off_preference: str | None = None
    eligible_process_ids: list[int] | None = None


class EmployeeAssignmentSummary(BaseModel):
    id: int
    brand_id: int
    brand_name: str
    process_id: int
    process_name: str
    process_code: str
    assignment_role: str
    allocation_percentage: int
    is_active: bool


class EmployeeOut(EmployeeBase):
    id: int
    created_at: datetime
    updated_at: datetime
    pod: PodMini | None = None
    eligible_processes: list[ProcessMini] = Field(default_factory=list)
    active_assignments: list[EmployeeAssignmentSummary] = Field(default_factory=list)
    assigned_brand_count: int = 0
    is_pod_lead: bool = False

    model_config = {"from_attributes": True}
