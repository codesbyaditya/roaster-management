import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Workflow } from "lucide-react";
import { api } from "@/services/api";
import { Badge, Button, Card, Input, Modal, PageHeader } from "@/components/ui";
import { useAuth } from "@/contexts/AuthContext";

export function ProcessesPage() {
  const qc = useQueryClient();
  const { hasRole } = useAuth();
  const isManager = hasRole("operations_manager");
  const [modalOpen, setModalOpen] = useState(false);
  const [err, setErr] = useState("");
  const [form, setForm] = useState({ name: "", code: "", description: "" });

  const { data: processes = [], isLoading } = useQuery({
    queryKey: ["processes"],
    queryFn: api.getProcesses,
  });

  const createMut = useMutation({
    mutationFn: api.createProcess,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["processes"] });
      qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      setModalOpen(false);
      setForm({ name: "", code: "", description: "" });
      setErr("");
    },
    onError: (e: Error) => setErr(e.message),
  });

  const toggleMut = useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) =>
      api.updateProcess(id, { is_active }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["processes"] }),
  });

  return (
    <div className="space-y-5">
      <PageHeader
        title="Operational Processes"
        description="Manage core D2C operational queues and dynamically add brand-specific processes."
        actions={
          isManager ? (
            <Button onClick={() => setModalOpen(true)}>
              <Plus className="w-4 h-4" />
              Add Process
            </Button>
          ) : undefined
        }
      />

      {isLoading ? (
        <div className="text-sm text-slate-500">Loading processes...</div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {processes.map((proc) => (
            <Card key={proc.id} className="p-5 flex flex-col justify-between space-y-4">
              <div>
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2">
                    <div className="w-8 h-8 rounded-md bg-blue-50 text-blue-600 flex items-center justify-center">
                      <Workflow className="w-4 h-4" />
                    </div>
                    <Badge variant="blue">{proc.code}</Badge>
                  </div>
                  <Badge variant={proc.is_active ? "green" : "slate"}>
                    {proc.is_active ? "Active" : "Inactive"}
                  </Badge>
                </div>
                <h3 className="font-semibold text-slate-900">{proc.name}</h3>
                <p className="text-xs text-slate-500 mt-1">
                  {proc.description || "Operational support process"}
                </p>
              </div>
              <div className="pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                <span className="text-slate-600">
                  <strong>{proc.brand_count}</strong> brands •{" "}
                  <strong>{proc.eligible_employee_count}</strong> eligible staff
                </span>
                {isManager && (
                  <button
                    onClick={() => toggleMut.mutate({ id: proc.id, is_active: !proc.is_active })}
                    className="text-blue-600 hover:underline font-medium"
                  >
                    {proc.is_active ? "Disable" : "Enable"}
                  </button>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Create New Process">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMut.mutate(form);
          }}
          className="space-y-4"
        >
          {err && (
            <div className="p-2.5 text-xs bg-rose-50 text-rose-700 border border-rose-200 rounded">
              {err}
            </div>
          )}
          <Input
            label="Process Name"
            required
            placeholder="e.g., Catalog & Marketplace Ops"
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
          <Input
            label="Process Code"
            required
            placeholder="e.g., CAT"
            value={form.code}
            onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })}
          />
          <Input
            label="Description"
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={createMut.isPending}>
              Create Process
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
