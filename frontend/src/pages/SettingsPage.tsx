import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, Database, History } from "lucide-react";
import { api } from "@/services/api";
import { Badge, Button, Card, CardHeader, ConfirmModal, PageHeader } from "@/components/ui";
import { useToast } from "@/components/ToastProvider";
import { useAuth } from "@/contexts/AuthContext";

export function SettingsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const { hasRole } = useAuth();
  const isManager = hasRole("operations_manager");
  const [confirmOpen, setConfirmOpen] = useState(false);

  const { data: logs = [] } = useQuery({
    queryKey: ["audit-logs"],
    queryFn: () => api.getAuditLogs(50),
  });

  const resetMut = useMutation({
    mutationFn: api.resetSeed,
    onSuccess: (res) => {
      setConfirmOpen(false);
      toast.success(
        `Reseeded: ${res.summary.employees} employees, ${res.summary.brands} brands, ${res.summary.pods} pods.`
      );
      qc.invalidateQueries();
    },
    onError: (e: Error) => {
      setConfirmOpen(false);
      toast.error(e.message);
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="System Settings & Audit Trail"
        description="Database tools, Swagger API reference, and detailed change audit logs."
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card className="lg:col-span-1">
          <CardHeader
            title="Database & Seed Control"
            subtitle="Reset all tables and repopulate sample dataset"
          />
          <div className="p-5 space-y-4 text-xs text-slate-600">
            <div className="flex items-center gap-2 text-slate-800 font-medium">
              <Database className="w-4 h-4 text-blue-600" />
              SQLAlchemy + Alembic (15 Relational Tables)
            </div>
            <p>
              Restores the clean 32-employee, 4-pod, 16-brand, 4-process dataset with leaves,
              holidays, and an initial December monthly roster.
            </p>
            <div className="space-y-2">
              {isManager && (
                <Button
                  variant="danger"
                  onClick={() => setConfirmOpen(true)}
                  disabled={resetMut.isPending}
                  className="w-full"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  Reset &amp; Reseed Database
                </Button>
              )}
              <a
                href={(() => {
                  const apiBase = import.meta.env.VITE_API_BASE_URL || "/api";
                  if (apiBase.startsWith("http")) {
                    return apiBase.replace(/\/api\/?$/, "") + "/docs";
                  }
                  return `${window.location.protocol}//${window.location.hostname}:8000/docs`;
                })()}
                target="_blank"
                rel="noreferrer"
                className="block text-center text-blue-600 font-medium hover:underline pt-1"
              >
                Open FastAPI Swagger Docs →
              </a>
            </div>
            <div className="p-3 bg-slate-50 border border-slate-200 rounded text-[11px] text-slate-500">
              <strong>Workspace Attribution:</strong> Changes are recorded under{" "}
              <code>Operations Manager</code> / <code>Pod Lead</code> in the audit log.
            </div>
          </div>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader
            title="Audit Trail"
            subtitle="Actor, action, previous value, new value, reason, and timestamp"
          />
          <div className="divide-y divide-slate-100 max-h-[520px] overflow-y-auto">
            {logs.map((l: any) => (
              <div key={l.id} className="px-4 py-3 text-xs space-y-1">
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <History className="w-3.5 h-3.5 text-slate-400" />
                    <Badge variant="blue">{l.action}</Badge>
                    <span className="font-semibold text-slate-900">{l.summary}</span>
                  </div>
                  <span className="text-[11px] text-slate-400 shrink-0">
                    {l.actor} • {new Date(l.created_at).toLocaleString()}
                  </span>
                </div>
                {(l.previous_value || l.new_value || l.reason) && (
                  <div className="text-[11px] text-slate-500 pl-5 flex flex-wrap gap-x-4">
                    {l.previous_value && <span>Prev: {l.previous_value}</span>}
                    {l.new_value && <span>New: {l.new_value}</span>}
                    {l.reason && <span>Reason: {l.reason}</span>}
                  </div>
                )}
              </div>
            ))}
          </div>
        </Card>
      </div>

      <ConfirmModal
        open={confirmOpen}
        onClose={() => setConfirmOpen(false)}
        onConfirm={() => resetMut.mutate()}
        title="Reset & Reseed Database?"
        message="This will erase any manual roster edits, added employees, or leave approvals made since last seed and restore the clean baseline dataset."
        confirmLabel="Yes, Reset Database"
        variant="danger"
        isPending={resetMut.isPending}
      />
    </div>
  );
}
