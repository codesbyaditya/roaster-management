import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Edit2, Award, Users, Store, Clock } from "lucide-react";
import { api } from "@/services/api";
import type { Pod } from "@/types";
import { Badge, Button, Card, CardHeader, Input, Modal, PageHeader, Select } from "@/components/ui";
import { useAuth } from "@/contexts/AuthContext";

export function PodsPage() {
  const qc = useQueryClient();
  const { hasRole } = useAuth();
  const isManager = hasRole("operations_manager");
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Pod | null>(null);
  const [formError, setFormError] = useState("");
  const [form, setForm] = useState({
    name: "",
    code: "",
    description: "",
    lead_employee_id: "",
    employee_ids: [] as number[],
  });

  const { data: pods = [], isLoading } = useQuery({ queryKey: ["pods"], queryFn: api.getPods });
  const { data: employees = [] } = useQuery({
    queryKey: ["employees"],
    queryFn: () => api.getEmployees(),
  });

  const saveMutation = useMutation({
    mutationFn: (payload: any) => (editing ? api.updatePod(editing.id, payload) : api.createPod(payload)),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["pods"] });
      qc.invalidateQueries({ queryKey: ["employees"] });
      qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      setModalOpen(false);
      setEditing(null);
      setFormError("");
    },
    onError: (err: Error) => setFormError(err.message),
  });

  const openCreate = () => {
    setEditing(null);
    setFormError("");
    setForm({
      name: "",
      code: `POD-${String.fromCharCode(65 + pods.length)}`,
      description: "",
      lead_employee_id: "",
      employee_ids: [],
    });
    setModalOpen(true);
  };

  const openEdit = (pod: Pod) => {
    setEditing(pod);
    setFormError("");
    setForm({
      name: pod.name,
      code: pod.code,
      description: pod.description || "",
      lead_employee_id: pod.lead_employee_id ? String(pod.lead_employee_id) : "",
      employee_ids: pod.employees.map((e) => e.id),
    });
    setModalOpen(true);
  };

  const toggleEmployee = (empId: number) => {
    setForm((prev) => ({
      ...prev,
      employee_ids: prev.employee_ids.includes(empId)
        ? prev.employee_ids.filter((id) => id !== empId)
        : [...prev.employee_ids, empId],
    }));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    saveMutation.mutate({
      name: form.name,
      code: form.code,
      description: form.description || null,
      lead_employee_id: form.lead_employee_id ? Number(form.lead_employee_id) : null,
      employee_ids: form.employee_ids,
    });
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Pods & Teams"
        description="Organize operational pods, assign pod leads, manage pod rosters, and track pod-wise capacity."
        actions={
          isManager ? (
            <Button onClick={openCreate}>
              <Plus className="w-4 h-4" />
              Create Pod
            </Button>
          ) : undefined
        }
      />

      {isLoading ? (
        <div className="text-sm text-slate-500">Loading pods...</div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {pods.map((pod) => (
            <Card key={pod.id} className="flex flex-col">
              <CardHeader
                title={`${pod.name} (${pod.code})`}
                subtitle={pod.description || "Operational pod"}
                action={
                  isManager ? (
                    <Button variant="secondary" size="sm" onClick={() => openEdit(pod)}>
                      <Edit2 className="w-3.5 h-3.5" />
                      Manage Pod
                    </Button>
                  ) : undefined
                }
              />
              <div className="p-5 space-y-4 flex-1">
                <div className="grid grid-cols-3 gap-3">
                  <div className="bg-slate-50 border border-slate-200 rounded-md p-3">
                    <div className="text-[11px] text-slate-500 flex items-center gap-1">
                      <Users className="w-3.5 h-3.5" /> Members
                    </div>
                    <div className="text-lg font-bold text-slate-900 mt-0.5">{pod.employee_count}</div>
                  </div>
                  <div className="bg-slate-50 border border-slate-200 rounded-md p-3">
                    <div className="text-[11px] text-slate-500 flex items-center gap-1">
                      <Store className="w-3.5 h-3.5" /> Brands
                    </div>
                    <div className="text-lg font-bold text-slate-900 mt-0.5">{pod.brand_count}</div>
                  </div>
                  <div className="bg-slate-50 border border-slate-200 rounded-md p-3">
                    <div className="text-[11px] text-slate-500 flex items-center gap-1">
                      <Clock className="w-3.5 h-3.5" /> Weekly Cap
                    </div>
                    <div className="text-lg font-bold text-slate-900 mt-0.5">
                      {pod.total_workload_hours}h
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-between bg-blue-50/70 border border-blue-200 rounded-md px-3.5 py-2.5">
                  <div className="flex items-center gap-2 text-xs">
                    <Award className="w-4 h-4 text-blue-600" />
                    <span className="text-slate-600">Designated Pod Lead:</span>
                    <span className="font-semibold text-slate-900">
                      {pod.lead_employee
                        ? `${pod.lead_employee.full_name} (${pod.lead_employee.employee_code})`
                        : "Not Assigned"}
                    </span>
                  </div>
                  <Badge variant={pod.lead_employee ? "blue" : "amber"}>
                    {pod.lead_employee ? "Lead Active" : "Needs Lead"}
                  </Badge>
                </div>

                <div>
                  <h4 className="text-xs font-semibold uppercase text-slate-500 mb-2">
                    Pod Roster ({pod.employees.length})
                  </h4>
                  <div className="flex flex-wrap gap-1.5">
                    {pod.employees.map((emp) => (
                      <span
                        key={emp.id}
                        className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-xs border ${
                          emp.id === pod.lead_employee_id
                            ? "bg-indigo-50 border-indigo-200 text-indigo-800 font-semibold"
                            : "bg-white border-slate-200 text-slate-700"
                        }`}
                      >
                        {emp.full_name}
                        <span className="text-[10px] text-slate-400">{emp.employee_code}</span>
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? `Manage ${editing.name}` : "Create Operational Pod"}
        subtitle="Set pod lead and assign or remove team members"
        maxWidth="max-w-2xl"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          {formError && (
            <div className="p-2.5 text-xs bg-rose-50 text-rose-700 border border-rose-200 rounded-md">
              {formError}
            </div>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input
              label="Pod Name"
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
            <Input
              label="Pod Code"
              required
              value={form.code}
              onChange={(e) => setForm({ ...form, code: e.target.value })}
            />
          </div>
          <Input
            label="Description"
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
          <Select
            label="Pod Lead"
            value={form.lead_employee_id}
            onChange={(e) => setForm({ ...form, lead_employee_id: e.target.value })}
          >
            <option value="">Select Pod Lead...</option>
            {employees
              .filter((e) => e.employment_status === "active")
              .map((e) => (
                <option key={e.id} value={e.id}>
                  {e.full_name} ({e.employee_code}) — {e.designation}
                </option>
              ))}
          </Select>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1.5">
              Pod Employees ({form.employee_ids.length} selected)
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 max-h-56 overflow-y-auto p-2 border border-slate-200 rounded-md bg-slate-50">
              {employees.map((emp) => {
                const checked = form.employee_ids.includes(emp.id);
                return (
                  <label
                    key={emp.id}
                    className={`flex items-center gap-2 px-2.5 py-1.5 rounded text-xs cursor-pointer border ${
                      checked
                        ? "bg-blue-50 border-blue-300 text-blue-900 font-medium"
                        : "bg-white border-slate-200 text-slate-700"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleEmployee(emp.id)}
                      className="rounded border-slate-300 text-blue-600"
                    />
                    <span className="truncate">
                      {emp.full_name} ({emp.employee_code})
                    </span>
                  </label>
                );
              })}
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button type="button" variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={saveMutation.isPending}>
              {saveMutation.isPending ? "Saving..." : "Save Pod"}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
