import type {
  AppNotification,
  Assignment,
  AuthUser,
  BackupCandidate,
  Brand,
  DashboardSummary,
  Employee,
  EmployeeAvailability,
  Leave,
  PlanComparison,
  Pod,
  ProcessItem,
  PublicHoliday,
  RosterAssignment,
  RosterConflict,
  RosterRunDetail,
  RosterRunSummary,
  WorkingRule,
} from "@/types";

const BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api";
const TOKEN_KEY = "rosteriq_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options?.headers || {}),
    },
    ...options,
  });
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/auth/login")) {
      window.dispatchEvent(new Event("rosteriq:unauthorized"));
    }
    let message = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      message = err.detail || err.message || message;
    } catch {
      // ignore parse failure
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Authentication
  login: (email: string, password: string) =>
    request<{ access_token: string; token_type: string; user: AuthUser }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  getMe: () => request<AuthUser>("/auth/me"),

  // Authenticated file export helper
  downloadExport: async (url: string, fallbackFilename: string) => {
    const token = getStoredToken();
    const res = await fetch(url, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    const blob = await res.blob();
    const disp = res.headers.get("Content-Disposition") || "";
    const match = disp.match(/filename="?([^"]+)"?/i);
    const filename = match ? match[1] : fallbackFilename;
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = objUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(objUrl);
  },
  // Dashboard & Reports
  getDashboardSummary: () => request<DashboardSummary>("/dashboard/summary"),
  getWorkloadReport: (rosterRunId?: number) =>
    request<{ roster_run: any; employee_workload: any[] }>(
      `/reports/workload${rosterRunId ? `?roster_run_id=${rosterRunId}` : ""}`
    ),
  getAuditLogs: (limit = 50) => request<any[]>(`/audit-logs?limit=${limit}`),
  resetSeed: () => request<{ message: string; summary: any }>("/system/reset-seed", { method: "POST" }),

  // Employees
  getEmployees: (params?: {
    search?: string;
    pod_id?: string | number;
    brand_id?: string | number;
    process_id?: string | number;
    status?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set("search", params.search);
    if (params?.pod_id) qs.set("pod_id", String(params.pod_id));
    if (params?.brand_id) qs.set("brand_id", String(params.brand_id));
    if (params?.process_id) qs.set("process_id", String(params.process_id));
    if (params?.status) qs.set("status", params.status);
    const q = qs.toString();
    return request<Employee[]>(`/employees${q ? `?${q}` : ""}`);
  },
  getEmployee: (id: number) => request<Employee>(`/employees/${id}`),
  createEmployee: (data: any) =>
    request<Employee>("/employees", { method: "POST", body: JSON.stringify(data) }),
  updateEmployee: (id: number, data: any) =>
    request<Employee>(`/employees/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deactivateEmployee: (id: number) =>
    request<{ message: string }>(`/employees/${id}`, { method: "DELETE" }),

  // Pods
  getPods: () => request<Pod[]>("/pods"),
  createPod: (data: any) => request<Pod>("/pods", { method: "POST", body: JSON.stringify(data) }),
  updatePod: (id: number, data: any) =>
    request<Pod>(`/pods/${id}`, { method: "PUT", body: JSON.stringify(data) }),

  // Brands & Working Rules
  getBrands: (podId?: number) =>
    request<Brand[]>(`/brands${podId ? `?pod_id=${podId}` : ""}`),
  createBrand: (data: any) => request<Brand>("/brands", { method: "POST", body: JSON.stringify(data) }),
  updateBrand: (id: number, data: any) =>
    request<Brand>(`/brands/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  addProcessToBrand: (brandId: number, data: any) =>
    request<Brand>(`/brands/${brandId}/processes`, { method: "POST", body: JSON.stringify(data) }),
  updateWorkingRule: (bpId: number, data: any) =>
    request<WorkingRule>(`/brand-processes/${bpId}/working-rule`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),

  // Processes
  getProcesses: () => request<ProcessItem[]>("/processes"),
  createProcess: (data: any) =>
    request<ProcessItem>("/processes", { method: "POST", body: JSON.stringify(data) }),
  updateProcess: (id: number, data: any) =>
    request<ProcessItem>(`/processes/${id}`, { method: "PUT", body: JSON.stringify(data) }),

  // Assignments
  getAssignments: (params?: { employee_id?: number; brand_id?: number; process_id?: number }) => {
    const qs = new URLSearchParams();
    if (params?.employee_id) qs.set("employee_id", String(params.employee_id));
    if (params?.brand_id) qs.set("brand_id", String(params.brand_id));
    if (params?.process_id) qs.set("process_id", String(params.process_id));
    const q = qs.toString();
    return request<Assignment[]>(`/assignments${q ? `?${q}` : ""}`);
  },
  createAssignment: (data: any) =>
    request<Assignment>("/assignments", { method: "POST", body: JSON.stringify(data) }),
  updateAssignment: (id: number, data: any) =>
    request<Assignment>(`/assignments/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteAssignment: (id: number) =>
    request<{ message: string }>(`/assignments/${id}`, { method: "DELETE" }),

  // Leaves, Availability, Holidays
  getLeaves: (params?: { employee_id?: number; status?: string }) => {
    const qs = new URLSearchParams();
    if (params?.employee_id) qs.set("employee_id", String(params.employee_id));
    if (params?.status) qs.set("status", params.status);
    const q = qs.toString();
    return request<Leave[]>(`/leaves${q ? `?${q}` : ""}`);
  },
  createLeave: (data: any) =>
    request<Leave>("/leaves", { method: "POST", body: JSON.stringify(data) }),
  updateLeave: (id: number, data: any) =>
    request<Leave>(`/leaves/${id}`, { method: "PUT", body: JSON.stringify(data) }),

  getAvailability: (employeeId?: number) =>
    request<EmployeeAvailability[]>(
      `/availability${employeeId ? `?employee_id=${employeeId}` : ""}`
    ),
  createAvailability: (data: any) =>
    request<EmployeeAvailability>("/availability", { method: "POST", body: JSON.stringify(data) }),
  deleteAvailability: (id: number) =>
    request<{ message: string }>(`/availability/${id}`, { method: "DELETE" }),

  getHolidays: () => request<PublicHoliday[]>("/holidays"),
  createHoliday: (data: any) =>
    request<PublicHoliday>("/holidays", { method: "POST", body: JSON.stringify(data) }),
  deleteHoliday: (id: number) =>
    request<{ message: string }>(`/holidays/${id}`, { method: "DELETE" }),

  // Roster & Conflicts
  generateRoster: (data: {
    month: number;
    year: number;
    scope_type: "company" | "pod";
    pod_id?: number | null;
    name?: string;
    strategy?: string;
  }) => request<RosterRunDetail>("/roster/generate", { method: "POST", body: JSON.stringify(data) }),
  comparePlans: (data: {
    month: number;
    year: number;
    scope_type: "company" | "pod";
    pod_id?: number | null;
  }) => request<PlanComparison[]>("/roster/compare", { method: "POST", body: JSON.stringify(data) }),
  getRosters: () => request<RosterRunSummary[]>("/roster"),
  getRosterDetail: (id: number) => request<RosterRunDetail>(`/roster/${id}`),
  validateRoster: (id: number) =>
    request<RosterRunDetail>(`/roster/${id}/validate`, { method: "POST" }),
  repairRoster: (id: number) =>
    request<RosterRunDetail>(`/roster/${id}/repair`, { method: "POST" }),
  submitApproval: (id: number) =>
    request<RosterRunSummary>(`/roster/${id}/submit-approval`, { method: "POST" }),
  approveRoster: (id: number) =>
    request<RosterRunSummary>(`/roster/${id}/approve`, { method: "POST" }),
  rejectRoster: (id: number, reason: string) =>
    request<RosterRunSummary>(`/roster/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ reason, actor: "Pod Lead" }),
    }),
  publishRoster: (id: number) =>
    request<RosterRunSummary>(`/roster/${id}/publish`, { method: "PUT" }),
  getBackupRecommendations: (rosterId: number, targetDate: string, brandProcessId: number) =>
    request<BackupCandidate[]>(
      `/roster/${rosterId}/backup-recommendations?target_date=${targetDate}&brand_process_id=${brandProcessId}`
    ),
  applyBackup: (
    rosterId: number,
    data: {
      conflict_id?: number | null;
      assignment_date: string;
      brand_process_id: number;
      employee_id: number;
      replace_assignment_id?: number | null;
      reason?: string;
    }
  ) =>
    request<RosterRunDetail>(`/roster/${rosterId}/apply-backup`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  updateRosterAssignment: (id: number, data: any) =>
    request<RosterAssignment>(`/roster/assignments/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  getConflicts: (params?: {
    roster_run_id?: number;
    month?: number;
    year?: number;
    brand_id?: number;
    process_id?: number;
    pod_id?: number;
    employee_id?: number;
    severity?: string;
    category?: string;
    resolved?: boolean;
  }) => {
    const qs = new URLSearchParams();
    if (params?.roster_run_id) qs.set("roster_run_id", String(params.roster_run_id));
    if (params?.month) qs.set("month", String(params.month));
    if (params?.year) qs.set("year", String(params.year));
    if (params?.brand_id) qs.set("brand_id", String(params.brand_id));
    if (params?.process_id) qs.set("process_id", String(params.process_id));
    if (params?.pod_id) qs.set("pod_id", String(params.pod_id));
    if (params?.employee_id) qs.set("employee_id", String(params.employee_id));
    if (params?.severity) qs.set("severity", params.severity);
    if (params?.category) qs.set("category", params.category);
    if (params?.resolved !== undefined) qs.set("resolved", String(params.resolved));
    const q = qs.toString();
    return request<RosterConflict[]>(`/conflicts${q ? `?${q}` : ""}`);
  },
  explainConflict: (id: number) =>
    request<{ conflict_id: number; explanation: string; suggested_resolution: string | null; blocks_publishing: boolean }>(
      `/conflicts/${id}/explain`
    ),
  toggleResolveConflict: (id: number) =>
    request<RosterConflict>(`/conflicts/${id}/resolve`, { method: "PUT" }),

  // Notifications
  getNotifications: (unreadOnly = false) =>
    request<AppNotification[]>(`/notifications?unread_only=${unreadOnly}`),
  markNotificationRead: (id: number) =>
    request<AppNotification>(`/notifications/${id}/read`, { method: "PUT" }),
  markAllNotificationsRead: () =>
    request<{ message: string }>("/notifications/read-all", { method: "PUT" }),

  // Export URLs
  getRosterExportUrl: (
    rosterId: number,
    format: "csv" | "xlsx",
    view: "company" | "employee" | "brand" | "process" = "company",
    filters?: { pod_id?: string | number; brand_id?: string | number; process_id?: string | number; employee_id?: string | number }
  ) => {
    const qs = new URLSearchParams({ format, view });
    if (filters?.pod_id) qs.set("pod_id", String(filters.pod_id));
    if (filters?.brand_id) qs.set("brand_id", String(filters.brand_id));
    if (filters?.process_id) qs.set("process_id", String(filters.process_id));
    if (filters?.employee_id) qs.set("employee_id", String(filters.employee_id));
    return `${BASE_URL}/exports/roster/${rosterId}?${qs.toString()}`;
  },
  getConflictsExportUrl: (rosterId: number, format: "csv" | "xlsx" = "csv") =>
    `${BASE_URL}/exports/conflicts/${rosterId}?format=${format}`,
};
