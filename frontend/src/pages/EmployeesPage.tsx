import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, Edit2, UserX, Eye, Award } from "lucide-react";
import { api } from "@/services/api";
import type { Employee } from "@/types";
import {
  Badge,
  Button,
  Card,
  ConfirmModal,
  Input,
  Modal,
  PageHeader,
  Select,
} from "@/components/ui";
import { useToast } from "@/components/ToastProvider";
import { useAuth } from "@/contexts/AuthContext";

const WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

export function EmployeesPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const { hasRole } = useAuth();
  const isManager = hasRole("operations_manager");
  const [search, setSearch] = useState("");
  const [podFilter, setPodFilter] = useState("");
  const [brandFilter, setBrandFilter] = useState("");
  const [processFilter, setProcessFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Employee | null>(null);
  const [profileEmp, setProfileEmp] = useState<Employee | null>(null);
  const [deactivateTarget, setDeactivateTarget] = useState<Employee | null>(null);
  const [formError, setFormError] = useState("");

  const [form, setForm] = useState({
    employee_code: "",
    full_name: "",
    email: "",
    phone: "",
    designation: "Brand Specialist",
    pod_id: "",
    joining_date: new Date().toISOString().slice(0, 10),
    employment_status: "active",
    workload_limit: 48,
    max_consecutive_days: 6,
    weekly_off_preference: "sunday",
    eligible_process_ids: [] as number[],
  });

  const { data: employees = [], isLoading } = useQuery({
    queryKey: ["employees", search, podFilter, brandFilter, processFilter, statusFilter],
    queryFn: () =>
      api.getEmployees({
        search: search || undefined,
        pod_id: podFilter || undefined,
        brand_id: brandFilter || undefined,
        process_id: processFilter || undefined,
        status: statusFilter || undefined,
      }),
  });

  const { data: pods = [] } = useQuery({ queryKey: ["pods"], queryFn: api.getPods });
  const { data: brands = [] } = useQuery({ queryKey: ["brands"], queryFn: () => api.getBrands() });
  const { data: processes = [] } = useQuery({ queryKey: ["processes"], queryFn: api.getProcesses });

  const saveMutation = useMutation({
    mutationFn: (payload: any) =>
      editing ? api.updateEmployee(editing.id, payload) : api.createEmployee(payload),
    onSuccess: () => {
      toast.success(editing ? "Employee updated." : "Employee added.");
      qc.invalidateQueries({ queryKey: ["employees"] });
      qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      setModalOpen(false);
      setEditing(null);
      setFormError("");
    },
    onError: (err: Error) => {
      setFormError(err.message);
      toast.error(err.message);
    },
  });

  const deactivateMutation = useMutation({
    mutationFn: (id: number) => api.deactivateEmployee(id),
    onSuccess: () => {
      toast.info("Employee deactivated.");
      setDeactivateTarget(null);
      qc.invalidateQueries({ queryKey: ["employees"] });
      qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const openCreate = () => {
    setEditing(null);
    setFormError("");
    setForm({
      employee_code: `EMP-${String(employees.length + 1).padStart(3, "0")}`,
      full_name: "",
      email: "",
      phone: "",
      designation: "Brand Specialist",
      pod_id: pods[0]?.id ? String(pods[0].id) : "",
      joining_date: new Date().toISOString().slice(0, 10),
      employment_status: "active",
      workload_limit: 48,
      max_consecutive_days: 6,
      weekly_off_preference: "sunday",
      eligible_process_ids: processes.slice(0, 2).map((p) => p.id),
    });
    setModalOpen(true);
  };

  const openEdit = (emp: Employee) => {
    setEditing(emp);
    setFormError("");
    setForm({
      employee_code: emp.employee_code,
      full_name: emp.full_name,
      email: emp.email,
      phone: emp.phone || "",
      designation: emp.designation,
      pod_id: emp.pod_id ? String(emp.pod_id) : "",
      joining_date: emp.joining_date,
      employment_status: emp.employment_status,
      workload_limit: emp.workload_limit,
      max_consecutive_days: emp.max_consecutive_days,
      weekly_off_preference: emp.weekly_off_preference,
      eligible_process_ids: emp.eligible_processes.map((p) => p.id),
    });
    setModalOpen(true);
  };

  const toggleProcess = (pid: number) => {
    setForm((prev) => ({
      ...prev,
      eligible_process_ids: prev.eligible_process_ids.includes(pid)
        ? prev.eligible_process_ids.filter((id) => id !== pid)
        : [...prev.eligible_process_ids, pid],
    }));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    saveMutation.mutate({
      ...form,
      pod_id: form.pod_id ? Number(form.pod_id) : null,
      workload_limit: Number(form.workload_limit),
      max_consecutive_days: Number(form.max_consecutive_days),
    });
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Employees"
        description={`Manage workforce directory (${employees.length} matching records), eligible processes, and capacity rules.`}
        actions={
          isManager ? (
            <Button onClick={openCreate}>
              <Plus className="w-4 h-4" />
              Add Employee
            </Button>
          ) : undefined
        }
      />

      {/* Search & Filters */}
      <Card className="p-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              placeholder="Search name, code, email..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 text-sm border border-slate-300 rounded-md focus:border-blue-500 focus:outline-none"
            />
          </div>
          <Select value={podFilter} onChange={(e) => setPodFilter(e.target.value)}>
            <option value="">All Pods</option>
            {pods.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
          <Select value={brandFilter} onChange={(e) => setBrandFilter(e.target.value)}>
            <option value="">All Brands</option>
            {brands.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </Select>
          <Select value={processFilter} onChange={(e) => setProcessFilter(e.target.value)}>
            <option value="">All Processes</option>
            {processes.map((pr) => (
              <option key={pr.id} value={pr.id}>
                {pr.code} — {pr.name}
              </option>
            ))}
          </Select>
          <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">All Statuses</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
            <option value="on_notice">On Notice</option>
          </Select>
        </div>
      </Card>

      {/* Employees Table */}
      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <th className="py-3 px-4">Employee</th>
                <th className="py-3 px-4">Pod &amp; Role</th>
                <th className="py-3 px-4">Eligible Processes</th>
                <th className="py-3 px-4">Assigned Brands</th>
                <th className="py-3 px-4">Weekly Off Pref</th>
                <th className="py-3 px-4">Capacity</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {isLoading ? (
                <tr>
                  <td colSpan={8} className="p-6 text-center text-slate-400">
                    Loading employees...
                  </td>
                </tr>
              ) : employees.length === 0 ? (
                <tr>
                  <td colSpan={8} className="p-6 text-center text-slate-400">
                    No employees found matching filters.
                  </td>
                </tr>
              ) : (
                employees.map((emp) => (
                  <tr key={emp.id} className="hover:bg-slate-50/70">
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs text-slate-500">{emp.employee_code}</span>
                        <span className="font-semibold text-slate-900">{emp.full_name}</span>
                        {emp.is_pod_lead && (
                          <Badge variant="purple">
                            <Award className="w-3 h-3 mr-1" />
                            Pod Lead
                          </Badge>
                        )}
                      </div>
                      <div className="text-xs text-slate-500 mt-0.5">{emp.email}</div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="font-medium text-slate-800">{emp.pod?.name || "Unassigned"}</div>
                      <div className="text-xs text-slate-500">{emp.designation}</div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex flex-wrap gap-1">
                        {emp.eligible_processes.map((p) => (
                          <Badge key={p.id} variant="blue">
                            {p.code}
                          </Badge>
                        ))}
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="text-xs text-slate-700 font-medium">
                        {emp.assigned_brand_count} brand{emp.assigned_brand_count === 1 ? "" : "s"}
                      </div>
                      <div className="text-[11px] text-slate-500 truncate max-w-[200px]">
                        {Array.from(new Set(emp.active_assignments.map((a) => a.brand_name))).join(", ") || "—"}
                      </div>
                    </td>
                    <td className="py-3 px-4 capitalize text-xs text-slate-700">
                      {emp.weekly_off_preference}
                    </td>
                    <td className="py-3 px-4 text-xs text-slate-700">
                      {emp.workload_limit}h / wk
                    </td>
                    <td className="py-3 px-4">
                      <Badge
                        variant={
                          emp.employment_status === "active"
                            ? "green"
                            : emp.employment_status === "on_notice"
                              ? "amber"
                              : "slate"
                        }
                      >
                        {emp.employment_status}
                      </Badge>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <div className="inline-flex items-center gap-1">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setProfileEmp(emp)}
                          title="View Profile"
                        >
                          <Eye className="w-3.5 h-3.5" />
                        </Button>
                        {isManager && (
                          <>
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => openEdit(emp)}
                              title="Edit"
                            >
                              <Edit2 className="w-3.5 h-3.5" />
                            </Button>
                            {emp.employment_status === "active" && (
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => setDeactivateTarget(emp)}
                                title="Deactivate"
                              >
                                <UserX className="w-3.5 h-3.5 text-rose-600" />
                              </Button>
                            )}
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Add / Edit Modal */}
      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? `Edit ${editing.full_name}` : "Add New Employee"}
        subtitle="Configure employee profile, pod membership, and eligible processes"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          {formError && (
            <div className="p-2.5 text-xs bg-rose-50 text-rose-700 border border-rose-200 rounded-md">
              {formError}
            </div>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input
              label="Employee ID"
              required
              value={form.employee_code}
              onChange={(e) => setForm({ ...form, employee_code: e.target.value })}
            />
            <Input
              label="Full Name"
              required
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
            />
            <Input
              label="Email"
              type="email"
              required
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
            />
            <Input
              label="Phone"
              value={form.phone}
              onChange={(e) => setForm({ ...form, phone: e.target.value })}
            />
            <Input
              label="Designation"
              required
              value={form.designation}
              onChange={(e) => setForm({ ...form, designation: e.target.value })}
            />
            <Select
              label="Pod"
              value={form.pod_id}
              onChange={(e) => setForm({ ...form, pod_id: e.target.value })}
            >
              <option value="">Unassigned</option>
              {pods.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
            <Input
              label="Joining Date"
              type="date"
              required
              value={form.joining_date}
              onChange={(e) => setForm({ ...form, joining_date: e.target.value })}
            />
            <Select
              label="Employment Status"
              value={form.employment_status}
              onChange={(e) => setForm({ ...form, employment_status: e.target.value })}
            >
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
              <option value="on_notice">On Notice</option>
            </Select>
            <Input
              label="Workload Limit (hrs/week)"
              type="number"
              min={8}
              max={84}
              value={form.workload_limit}
              onChange={(e) => setForm({ ...form, workload_limit: Number(e.target.value) })}
            />
            <Select
              label="Weekly-Off Preference"
              value={form.weekly_off_preference}
              onChange={(e) => setForm({ ...form, weekly_off_preference: e.target.value })}
            >
              {WEEKDAYS.map((d) => (
                <option key={d} value={d} className="capitalize">
                  {d.charAt(0).toUpperCase() + d.slice(1)}
                </option>
              ))}
            </Select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1.5">
              Eligible Processes
            </label>
            <div className="flex flex-wrap gap-2">
              {processes.map((proc) => {
                const active = form.eligible_process_ids.includes(proc.id);
                return (
                  <button
                    key={proc.id}
                    type="button"
                    onClick={() => toggleProcess(proc.id)}
                    className={`px-3 py-1.5 rounded-md text-xs font-medium border transition-colors ${
                      active
                        ? "bg-blue-600 text-white border-blue-600"
                        : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
                    }`}
                  >
                    {proc.code} — {proc.name}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button type="button" variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={saveMutation.isPending}>
              {saveMutation.isPending ? "Saving..." : editing ? "Save Changes" : "Create Employee"}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Profile Modal */}
      <Modal
        open={!!profileEmp}
        onClose={() => setProfileEmp(null)}
        title={profileEmp ? `${profileEmp.full_name} (${profileEmp.employee_code})` : ""}
        subtitle={profileEmp?.designation}
      >
        {profileEmp && (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-3 bg-slate-50 p-3.5 rounded-lg border border-slate-200 text-xs">
              <div>
                <span className="text-slate-500">Email:</span>{" "}
                <span className="font-medium text-slate-900">{profileEmp.email}</span>
              </div>
              <div>
                <span className="text-slate-500">Phone:</span>{" "}
                <span className="font-medium text-slate-900">{profileEmp.phone || "—"}</span>
              </div>
              <div>
                <span className="text-slate-500">Pod:</span>{" "}
                <span className="font-medium text-slate-900">{profileEmp.pod?.name || "—"}</span>
              </div>
              <div>
                <span className="text-slate-500">Joining Date:</span>{" "}
                <span className="font-medium text-slate-900">{profileEmp.joining_date}</span>
              </div>
              <div>
                <span className="text-slate-500">Workload Limit:</span>{" "}
                <span className="font-medium text-slate-900">{profileEmp.workload_limit} hrs/week</span>
              </div>
              <div>
                <span className="text-slate-500">Preferred Off:</span>{" "}
                <span className="font-medium capitalize text-slate-900">
                  {profileEmp.weekly_off_preference}
                </span>
              </div>
            </div>

            <div>
              <h4 className="text-xs font-semibold uppercase text-slate-500 mb-2">
                Eligible Processes
              </h4>
              <div className="flex flex-wrap gap-1.5">
                {profileEmp.eligible_processes.map((p) => (
                  <Badge key={p.id} variant="blue">
                    {p.code} — {p.name}
                  </Badge>
                ))}
              </div>
            </div>

            <div>
              <h4 className="text-xs font-semibold uppercase text-slate-500 mb-2">
                Active Brand &amp; Process Assignments ({profileEmp.active_assignments.length})
              </h4>
              {profileEmp.active_assignments.length === 0 ? (
                <p className="text-xs text-slate-400">No active assignments.</p>
              ) : (
                <div className="border border-slate-200 rounded-md divide-y divide-slate-100">
                  {profileEmp.active_assignments.map((a) => (
                    <div key={a.id} className="px-3 py-2 flex items-center justify-between text-xs">
                      <div>
                        <span className="font-semibold text-slate-900">{a.brand_name}</span>
                        <span className="text-slate-400 mx-1.5">•</span>
                        <span className="text-blue-700 font-medium">{a.process_code}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge variant={a.assignment_role === "primary" ? "green" : "slate"}>
                          {a.assignment_role}
                        </Badge>
                        <span className="text-slate-500">{a.allocation_percentage}%</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>

      <ConfirmModal
        open={!!deactivateTarget}
        onClose={() => setDeactivateTarget(null)}
        onConfirm={() => deactivateTarget && deactivateMutation.mutate(deactivateTarget.id)}
        title="Deactivate Employee?"
        message={`Deactivate ${deactivateTarget?.full_name} (${deactivateTarget?.employee_code})? They will be excluded from future roster generation.`}
        confirmLabel="Deactivate"
        variant="danger"
        isPending={deactivateMutation.isPending}
      />
    </div>
  );
}
