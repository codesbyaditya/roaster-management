import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2, Grid, List } from "lucide-react";
import { api } from "@/services/api";
import { Badge, Button, Card, CardHeader, Input, Modal, PageHeader, Select } from "@/components/ui";

export function AssignmentsPage() {
  const qc = useQueryClient();
  const [viewMode, setViewMode] = useState<"matrix" | "list">("matrix");
  const [brandFilter, setBrandFilter] = useState("");
  const [empFilter, setEmpFilter] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [err, setErr] = useState("");

  const [form, setForm] = useState({
    employee_id: "",
    brand_id: "",
    process_id: "",
    assignment_role: "primary",
    allocation_percentage: 100,
    notes: "",
  });

  const { data: assignments = [], isLoading } = useQuery({
    queryKey: ["assignments", brandFilter, empFilter],
    queryFn: () =>
      api.getAssignments({
        brand_id: brandFilter ? Number(brandFilter) : undefined,
        employee_id: empFilter ? Number(empFilter) : undefined,
      }),
  });
  const { data: employees = [] } = useQuery({
    queryKey: ["employees"],
    queryFn: () => api.getEmployees({ status: "active" }),
  });
  const { data: brands = [] } = useQuery({ queryKey: ["brands"], queryFn: () => api.getBrands() });
  const { data: processes = [] } = useQuery({ queryKey: ["processes"], queryFn: api.getProcesses });

  const createMut = useMutation({
    mutationFn: api.createAssignment,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["assignments"] });
      qc.invalidateQueries({ queryKey: ["brands"] });
      qc.invalidateQueries({ queryKey: ["employees"] });
      setModalOpen(false);
      setErr("");
    },
    onError: (e: Error) => setErr(e.message),
  });

  const updateRoleMut = useMutation({
    mutationFn: ({ id, assignment_role }: { id: number; assignment_role: string }) =>
      api.updateAssignment(id, { assignment_role }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["assignments"] });
      qc.invalidateQueries({ queryKey: ["brands"] });
    },
  });

  const deleteMut = useMutation({
    mutationFn: api.deleteAssignment,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["assignments"] });
      qc.invalidateQueries({ queryKey: ["brands"] });
      qc.invalidateQueries({ queryKey: ["employees"] });
    },
  });

  const openModal = (presetBrandId?: number, presetProcId?: number) => {
    setErr("");
    setForm({
      employee_id: employees[0]?.id ? String(employees[0].id) : "",
      brand_id: presetBrandId ? String(presetBrandId) : brands[0]?.id ? String(brands[0].id) : "",
      process_id: presetProcId ? String(presetProcId) : processes[0]?.id ? String(processes[0].id) : "",
      assignment_role: "primary",
      allocation_percentage: 100,
      notes: "",
    });
    setModalOpen(true);
  };

  // Build Brand x Process Matrix
  const displayedBrands = brandFilter
    ? brands.filter((b) => b.id === Number(brandFilter))
    : brands;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Resource Allocation Matrix"
        description="Manage Employee → Brand → Process mappings including primary, shared, and backup coverage."
        actions={
          <>
            <div className="inline-flex rounded-md border border-slate-300 bg-white overflow-hidden">
              <button
                onClick={() => setViewMode("matrix")}
                className={`px-3 py-1.5 text-xs font-medium flex items-center gap-1.5 ${
                  viewMode === "matrix" ? "bg-blue-600 text-white" : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                <Grid className="w-3.5 h-3.5" /> Matrix
              </button>
              <button
                onClick={() => setViewMode("list")}
                className={`px-3 py-1.5 text-xs font-medium flex items-center gap-1.5 ${
                  viewMode === "list" ? "bg-blue-600 text-white" : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                <List className="w-3.5 h-3.5" /> Table ({assignments.length})
              </button>
            </div>
            <Button onClick={() => openModal()}>
              <Plus className="w-4 h-4" />
              New Assignment
            </Button>
          </>
        }
      />

      <Card className="p-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-w-xl">
          <Select value={brandFilter} onChange={(e) => setBrandFilter(e.target.value)}>
            <option value="">All Brands</option>
            {brands.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </Select>
          <Select value={empFilter} onChange={(e) => setEmpFilter(e.target.value)}>
            <option value="">All Employees</option>
            {employees.map((e) => (
              <option key={e.id} value={e.id}>
                {e.full_name} ({e.employee_code})
              </option>
            ))}
          </Select>
        </div>
      </Card>

      {isLoading ? (
        <div className="text-sm text-slate-500">Loading assignments...</div>
      ) : viewMode === "matrix" ? (
        <Card className="overflow-hidden">
          <CardHeader
            title="Brand × Process Allocation Matrix"
            subtitle="Click '+' inside any cell to assign primary or backup coverage"
          />
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold uppercase text-slate-500">
                  <th className="py-3 px-4 min-w-[200px]">Brand</th>
                  {processes.map((p) => (
                    <th key={p.id} className="py-3 px-3 min-w-[180px]">
                      {p.code} — {p.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {displayedBrands.map((brand) => (
                  <tr key={brand.id} className="hover:bg-slate-50/50 align-top">
                    <td className="py-3 px-4">
                      <div className="font-semibold text-slate-900">{brand.name}</div>
                      <div className="text-[11px] text-slate-500">
                        {brand.pod?.name} • {brand.is_single_resource ? "Single-Resource" : "Multi-Resource"}
                      </div>
                    </td>
                    {processes.map((proc) => {
                      const bp = brand.brand_processes.find((x) => x.process_id === proc.id);
                      if (!bp) {
                        return (
                          <td key={proc.id} className="py-3 px-3 text-slate-300 bg-slate-50/30">
                            —
                          </td>
                        );
                      }
                      const cellAssignments = assignments.filter(
                        (a) => a.brand_id === brand.id && a.process_id === proc.id
                      );
                      return (
                        <td key={proc.id} className="py-2.5 px-3">
                          <div className="space-y-1.5">
                            {cellAssignments.map((a) => (
                              <div
                                key={a.id}
                                className="flex items-center justify-between gap-1.5 bg-white border border-slate-200 rounded px-2 py-1"
                              >
                                <div className="truncate">
                                  <span className="font-medium text-slate-800">{a.employee_name}</span>
                                  <span className="text-[10px] text-slate-400 ml-1">
                                    ({a.allocation_percentage}%)
                                  </span>
                                </div>
                                <div className="flex items-center gap-1 shrink-0">
                                  <Badge
                                    variant={
                                      a.assignment_role === "primary"
                                        ? "green"
                                        : a.assignment_role === "shared"
                                          ? "blue"
                                          : "amber"
                                    }
                                  >
                                    {a.assignment_role}
                                  </Badge>
                                  <button
                                    onClick={() => deleteMut.mutate(a.id)}
                                    className="text-slate-400 hover:text-rose-600"
                                    title="Remove"
                                  >
                                    <Trash2 className="w-3 h-3" />
                                  </button>
                                </div>
                              </div>
                            ))}
                            <button
                              onClick={() => openModal(brand.id, proc.id)}
                              className="text-[11px] text-blue-600 hover:underline font-medium"
                            >
                              + Assign
                            </button>
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-sm">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold uppercase text-slate-500">
                  <th className="py-3 px-4">Employee</th>
                  <th className="py-3 px-4">Brand</th>
                  <th className="py-3 px-4">Process</th>
                  <th className="py-3 px-4">Role</th>
                  <th className="py-3 px-4">Allocation %</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {assignments.map((a) => (
                  <tr key={a.id} className="hover:bg-slate-50">
                    <td className="py-2.5 px-4 font-medium text-slate-900">
                      {a.employee_name} <span className="text-slate-400">({a.employee_code})</span>
                    </td>
                    <td className="py-2.5 px-4">{a.brand_name}</td>
                    <td className="py-2.5 px-4">
                      <Badge variant="blue">{a.process_code}</Badge> {a.process_name}
                    </td>
                    <td className="py-2.5 px-4">
                      <select
                        value={a.assignment_role}
                        onChange={(e) =>
                          updateRoleMut.mutate({ id: a.id, assignment_role: e.target.value })
                        }
                        className="border border-slate-300 rounded px-2 py-1 text-xs bg-white"
                      >
                        <option value="primary">Primary</option>
                        <option value="shared">Shared</option>
                        <option value="backup">Backup</option>
                      </select>
                    </td>
                    <td className="py-2.5 px-4">{a.allocation_percentage}%</td>
                    <td className="py-2.5 px-4 text-right">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => deleteMut.mutate(a.id)}
                      >
                        <Trash2 className="w-3.5 h-3.5 text-rose-600" />
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Create Resource Assignment"
        subtitle="Link an eligible employee to a Brand + Process queue"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMut.mutate({
              employee_id: Number(form.employee_id),
              brand_id: Number(form.brand_id),
              process_id: Number(form.process_id),
              assignment_role: form.assignment_role,
              allocation_percentage: Number(form.allocation_percentage),
              notes: form.notes || null,
            });
          }}
          className="space-y-4"
        >
          {err && (
            <div className="p-2.5 text-xs bg-rose-50 text-rose-700 border border-rose-200 rounded">
              {err}
            </div>
          )}
          <Select
            label="Employee"
            value={form.employee_id}
            onChange={(e) => setForm({ ...form, employee_id: e.target.value })}
          >
            {employees.map((e) => (
              <option key={e.id} value={e.id}>
                {e.full_name} ({e.employee_code}) — {e.eligible_processes.map((p) => p.code).join(", ")}
              </option>
            ))}
          </Select>
          <div className="grid grid-cols-2 gap-3">
            <Select
              label="Brand"
              value={form.brand_id}
              onChange={(e) => setForm({ ...form, brand_id: e.target.value })}
            >
              {brands.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </Select>
            <Select
              label="Process"
              value={form.process_id}
              onChange={(e) => setForm({ ...form, process_id: e.target.value })}
            >
              {processes.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.code} — {p.name}
                </option>
              ))}
            </Select>
            <Select
              label="Assignment Role"
              value={form.assignment_role}
              onChange={(e) => setForm({ ...form, assignment_role: e.target.value })}
            >
              <option value="primary">Primary</option>
              <option value="shared">Shared</option>
              <option value="backup">Backup</option>
            </Select>
            <Input
              label="Allocation %"
              type="number"
              min={10}
              max={100}
              step={10}
              value={form.allocation_percentage}
              onChange={(e) =>
                setForm({ ...form, allocation_percentage: Number(e.target.value) })
              }
            />
          </div>
          <Input
            label="Notes"
            value={form.notes}
            onChange={(e) => setForm({ ...form, notes: e.target.value })}
          />
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button type="button" variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={createMut.isPending}>
              {createMut.isPending ? "Assigning..." : "Save Assignment"}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
