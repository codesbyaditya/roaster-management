export type UserRole = "operations_manager" | "pod_lead" | "employee";

export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  employee_id: number | null;
  is_active: boolean;
  created_at: string;
}

export interface ProcessMini {
  id: number;
  name: string;
  code: string;
}

export interface PodMini {
  id: number;
  name: string;
  code: string;
}

export interface EmployeeMini {
  id: number;
  employee_code: string;
  full_name: string;
  designation: string;
  employment_status: string;
}

export interface Pod {
  id: number;
  name: string;
  code: string;
  description: string | null;
  lead_employee_id: number | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  lead_employee: EmployeeMini | null;
  employee_count: number;
  brand_count: number;
  total_workload_hours: number;
  employees: EmployeeMini[];
}

export interface EmployeeAssignmentSummary {
  id: number;
  brand_id: number;
  brand_name: string;
  process_id: number;
  process_name: string;
  process_code: string;
  assignment_role: string;
  allocation_percentage: number;
  is_active: boolean;
}

export interface Employee {
  id: number;
  employee_code: string;
  full_name: string;
  email: string;
  phone: string | null;
  designation: string;
  pod_id: number | null;
  joining_date: string;
  employment_status: "active" | "inactive" | "on_notice";
  workload_limit: number;
  max_consecutive_days: number;
  weekly_off_preference: string;
  created_at: string;
  updated_at: string;
  pod: PodMini | null;
  eligible_processes: ProcessMini[];
  active_assignments: EmployeeAssignmentSummary[];
  assigned_brand_count: number;
  is_pod_lead: boolean;
}

export interface ProcessItem {
  id: number;
  name: string;
  code: string;
  description: string | null;
  is_active: boolean;
  created_at: string;
  brand_count: number;
  eligible_employee_count: number;
}

export interface WorkingRule {
  id: number;
  brand_process_id: number;
  operating_mode: string;
  works_mon: boolean;
  works_tue: boolean;
  works_wed: boolean;
  works_thu: boolean;
  works_fri: boolean;
  works_sat: boolean;
  works_sun: boolean;
  sunday_policy: "working" | "off" | "reduced";
  public_holiday_policy: "working" | "off" | "optional";
  min_staffing: number;
  max_staffing: number;
  sunday_min_staffing: number | null;
  weekday_staffing_overrides: string | null;
  required_working_hours: number;
  shift_window: string;
  updated_at: string;
}

export interface BrandProcess {
  id: number;
  brand_id: number;
  process_id: number;
  process_name: string;
  process_code: string;
  is_active: boolean;
  notes: string | null;
  working_rule: WorkingRule | null;
  assigned_employees: EmployeeMini[];
}

export interface Brand {
  id: number;
  name: string;
  code: string;
  client_name: string;
  description: string | null;
  pod_id: number | null;
  operational_status: "active" | "paused" | "onboarding" | "inactive";
  created_at: string;
  updated_at: string;
  pod: PodMini | null;
  brand_processes: BrandProcess[];
  assigned_employee_count: number;
  is_single_resource: boolean;
}

export interface Assignment {
  id: number;
  employee_id: number;
  employee_code: string;
  employee_name: string;
  pod_name: string | null;
  brand_id: number;
  brand_name: string;
  brand_code: string;
  process_id: number;
  process_name: string;
  process_code: string;
  brand_process_id: number;
  assignment_role: "primary" | "backup" | "shared";
  allocation_percentage: number;
  is_active: boolean;
  effective_from: string | null;
  effective_to: string | null;
  notes: string | null;
  created_at: string;
}

export interface Leave {
  id: number;
  employee_id: number;
  employee_code: string;
  employee_name: string;
  pod_name: string | null;
  leave_type: "planned" | "sick" | "casual" | "comp_off" | "temporary_unavailability";
  start_date: string;
  end_date: string;
  status: "pending" | "approved" | "rejected" | "cancelled";
  reason: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  created_at: string;
}

export interface EmployeeAvailability {
  id: number;
  employee_id: number;
  employee_name: string;
  employee_code: string;
  entry_type: "weekly_off" | "comp_off" | "temporary_unavailability";
  day_of_week: number | null;
  specific_date: string | null;
  is_available: boolean;
  reason: string | null;
  is_active: boolean;
  created_at: string;
}

export interface PublicHoliday {
  id: number;
  name: string;
  holiday_date: string;
  holiday_type: "national" | "regional" | "company";
  description: string | null;
  is_active: boolean;
  created_at: string;
}

export interface RosterAssignment {
  id: number;
  roster_run_id: number;
  assignment_date: string;
  employee_id: number;
  employee_code: string;
  employee_name: string;
  pod_id: number | null;
  pod_name: string | null;
  brand_id: number | null;
  brand_name: string | null;
  process_id: number | null;
  process_code: string | null;
  process_name: string | null;
  brand_process_id: number | null;
  shift_status: "working" | "weekly_off" | "leave" | "comp_off" | "holiday_off" | "unavailable" | "not_required";
  hours: number;
  is_manual_override: boolean;
  notes: string | null;
}

export interface RosterConflict {
  id: number;
  roster_run_id: number;
  conflict_date: string;
  brand_id: number | null;
  brand_name: string | null;
  process_id: number | null;
  process_code: string | null;
  process_name: string | null;
  brand_process_id: number | null;
  employee_id: number | null;
  employee_name: string | null;
  conflict_type: string;
  category: "critical_conflict" | "coverage_gap" | "employee_conflict" | "preference_violation" | "warning";
  severity: "critical" | "high" | "medium" | "low";
  blocks_publishing: boolean;
  required_staff: number;
  assigned_staff: number;
  description: string;
  ai_explanation: string | null;
  suggested_resolution: string | null;
  is_resolved: boolean;
}

export interface BrandProcessCoverageRow {
  brand_id: number;
  brand_name: string;
  brand_code: string;
  process_id: number;
  process_code: string;
  process_name: string;
  brand_process_id: number;
  operating_days: number;
  required_slots: number;
  covered_slots: number;
  gap_slots: number;
  coverage_percentage: number;
}

export interface RosterRunSummary {
  id: number;
  name: string;
  month: number;
  year: number;
  scope_type: "company" | "pod";
  pod_id: number | null;
  pod_name: string | null;
  status: "draft" | "generated" | "validated" | "pending_approval" | "approved" | "published" | "rejected" | "archived";
  strategy: string;
  version: number;
  total_required_slots: number;
  total_covered_slots: number;
  coverage_percentage: number;
  conflict_count: number;
  gap_count: number;
  blocking_conflict_count: number;
  engine_used: string;
  generated_by: string;
  submitted_by: string | null;
  approved_by: string | null;
  rejection_reason: string | null;
  validated_at: string | null;
  published_at: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface BackupCandidate {
  employee_id: number;
  employee_code: string;
  employee_name: string;
  pod_id: number | null;
  pod_name: string | null;
  same_pod: boolean;
  already_assigned_to_brand: boolean;
  score: number;
  is_available: boolean;
  would_cause_conflict: boolean;
  existing_brands_on_date: string[];
  monthly_working_days: number;
  weekly_working_days: number;
  max_weekly_days: number;
  reasons: string[];
  impact_summary: string;
}

export interface PlanComparison {
  strategy: "max_coverage" | "weekly_off_fairness" | "balanced_preferences";
  label: string;
  description: string;
  coverage_percentage: number;
  total_required_slots: number;
  total_covered_slots: number;
  critical_conflicts: number;
  other_conflicts: number;
  preference_violations: number;
  weekly_off_spread: number;
  avg_working_days: number;
  validation_status: string;
  eligible_for_approval: boolean;
  fairness_summary: any[];
}

export interface AppNotification {
  id: number;
  title: string;
  message: string;
  category: string;
  severity: "critical" | "warning" | "info" | "success";
  entity_type: string | null;
  entity_id: number | null;
  is_read: boolean;
  created_at: string;
}

export interface RosterRunDetail extends RosterRunSummary {
  assignments: RosterAssignment[];
  conflicts: RosterConflict[];
  coverage_breakdown: BrandProcessCoverageRow[];
  fairness_summary: any[];
}

export interface DashboardSummary {
  total_employees: number;
  active_employees: number;
  active_brands: number;
  total_brands: number;
  total_processes: number;
  total_pods: number;
  employees_working_today: number;
  employees_on_leave_today: number;
  weekly_offs_today: number;
  employees_unavailable_today: number;
  pending_leave_requests: number;
  brands_insufficient_staffing: number;
  latest_roster_status: string | null;
  coverage_percentage: number;
  unresolved_coverage_gaps: number;
  critical_conflicts_count: number;
  latest_roster_id: number | null;
  latest_roster_name: string | null;
  brand_coverage_chart: Array<{
    brand: string;
    coverage: number;
    required: number;
    covered: number;
  }>;
  pod_distribution: Array<{
    pod: string;
    code: string;
    employees: number;
    brands: number;
  }>;
  upcoming_leaves: Leave[];
  recent_activity: Array<{
    id: number;
    entity_type: string;
    action: string;
    actor: string;
    summary: string;
    created_at: string;
  }>;
  critical_warnings: Array<{
    id: number;
    date: string;
    severity: string;
    type: string;
    brand: string | null;
    process: string | null;
    description: string;
    resolution: string | null;
  }>;
}
