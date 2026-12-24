import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Sparkles,
  UserPlus,
  Download,
  ShieldAlert,
} from "lucide-react";
import { api } from "@/services/api";
import type { RosterConflict } from "@/types";
import { Badge, Button, Card, Modal, PageHeader, Select } from "@/components/ui";
import { BackupModal } from "@/components/BackupModal";
import { useToast } from "@/components/ToastProvider";

const CATEGORY_TABS = [
  { id: "", label: "All Issues" },
  { id: "critical_conflict", label: "Critical Conflicts" },
  { id: "coverage_gap", label: "Coverage Gaps" },
  { id: "employee_conflict", label: "Employee Conflicts" },
  { id: "preference_violation", label: "Preference Violations" },
  { id: "warning", label: "Warnings" },
];

export function ConflictsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const [categoryTab, setCategoryTab] = useState("");
  const [runFilter, setRunFilter] = useState("");
  const [podFilter, setPodFilter] = useState("");
  const [brandFilter, setBrandFilter] = useState("");
  const [processFilter, setProcessFilter] = useState("");
  const [empFilter, setEmpFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [resolvedFilter, setResolvedFilter] = useState("false");

  const [explainData, setExplainData] = useState<{
    conflict: RosterConflict;
    explanation: string;
    suggested_resolution: string | null;
  } | null>(null);
  const [backupTarget, setBackupTarget] = useState<RosterConflict | null>(null);

  const { data: runs = [] } = useQuery({ queryKey: ["rosters"], queryFn: api.getRosters });
  const { data: pods = [] } = useQuery({ queryKey: ["pods"], queryFn: api.getPods });
  const { data: brands = [] } = useQuery({ queryKey: ["brands"], queryFn: () => api.getBrands() });
  const { data: processes = [] } = useQuery({ queryKey: ["processes"], queryFn: api.getProcesses });
  const { data: employees = [] } = useQuery({ queryKey: ["employees"], queryFn: () => api.getEmployees() });

  const { data: conflicts = [], isLoading } = useQuery({
    queryKey: [
      "conflicts",
      runFilter,
      podFilter,
      brandFilter,
      processFilter,
      empFilter,
      severityFilter,
      categoryTab,
      resolvedFilter,
    ],
    queryFn: () =>
      api.getConflicts({
        roster_run_id: runFilter ? Number(runFilter) : undefined,
        pod_id: podFilter ? Number(podFilter) : undefined,
        brand_id: brandFilter ? Number(brandFilter) : undefined,
        process_id: processFilter ? Number(processFilter) : undefined,
        employee_id: empFilter ? Number(empFilter) : undefined,
        severity: severityFilter || undefined,
        category: categoryTab || undefined,
        resolved: resolvedFilter === "all" ? undefined : resolvedFilter === "true",
      }),
  });

  const resolveMut = useMutation({
    mutationFn: api.toggleResolveConflict,
    onSuccess: () => {
      toast.success("Conflict status updated.");
      qc.invalidateQueries({ queryKey: ["conflicts"] });
      qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const explainMut = useMutation({
    mutationFn: (c: RosterConflict) => api.explainConflict(c.id).then((res) => ({ c, res })),
    onSuccess: ({ c, res }) => {
      setExplainData({
        conflict: c,
        explanation: res.explanation,
        suggested_resolution: res.suggested_resolution,
      });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const activeExportRunId = runFilter ? Number(runFilter) : runs[0]?.id;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Conflict Detection & Resolution"
        description="Inspect critical conflicts, coverage gaps, employee overlaps, preference notices, and find backup coverage."
        actions={
          activeExportRunId && (
            <div className="flex items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() =>
                  api
                    .downloadExport(
                      api.getConflictsExportUrl(activeExportRunId, "csv"),
                      `conflicts_run_${activeExportRunId}.csv`
                    )
                    .catch((e: Error) => toast.error(e.message))
                }
              >
                <Download className="w-3.5 h-3.5" /> Export CSV
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() =>
                  api
                    .downloadExport(
                      api.getConflictsExportUrl(activeExportRunId, "xlsx"),
                      `conflicts_run_${activeExportRunId}.xlsx`
                    )
                    .catch((e: Error) => toast.error(e.message))
                }
              >
                <Download className="w-3.5 h-3.5" /> Export Excel
              </Button>
            </div>
          )
        }
      />

      {/* Category Tabs */}
      <div className="flex flex-wrap gap-1.5 bg-white p-1.5 rounded-lg border border-slate-200">
        {CATEGORY_TABS.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setCategoryTab(tab.id)}
            className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
              categoryTab === tab.id
                ? "bg-blue-600 text-white"
                : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Filters */}
      <Card className="p-4">
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5">
          <Select value={runFilter} onChange={(e) => setRunFilter(e.target.value)}>
            <option value="">All Roster Runs</option>
            {runs.map((r) => (
              <option key={r.id} value={r.id}>
                #{r.id} {r.name}
              </option>
            ))}
          </Select>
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
                {pr.code}
              </option>
            ))}
          </Select>
          <Select value={empFilter} onChange={(e) => setEmpFilter(e.target.value)}>
            <option value="">All Employees</option>
            {employees.map((e) => (
              <option key={e.id} value={e.id}>
                {e.full_name}
              </option>
            ))}
          </Select>
          <Select value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
            <option value="">All Severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </Select>
          <Select value={resolvedFilter} onChange={(e) => setResolvedFilter(e.target.value)}>
            <option value="false">Unresolved Only</option>
            <option value="true">Resolved Only</option>
            <option value="all">All</option>
          </Select>
        </div>
      </Card>

      <Card className="overflow-hidden">
        {isLoading ? (
          <div className="p-6 text-sm text-slate-500">Loading conflicts...</div>
        ) : conflicts.length === 0 ? (
          <div className="p-8 text-center text-sm text-emerald-700 bg-emerald-50/40">
            No conflicts matching the selected filters.
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {conflicts.map((c) => (
              <div
                key={c.id}
                className="p-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 hover:bg-slate-50/70"
              >
                <div className="space-y-1.5 text-xs">
                  <div className="flex items-center gap-2 flex-wrap">
                    <AlertTriangle
                      className={`w-4 h-4 ${
                        c.severity === "critical"
                          ? "text-rose-600"
                          : c.severity === "high"
                            ? "text-amber-600"
                            : "text-blue-600"
                      }`}
                    />
                    <span className="font-semibold text-slate-900">
                      {c.conflict_date} • {c.brand_name || c.employee_name || "General"}{" "}
                      {c.process_code ? `(${c.process_code})` : ""}
                    </span>
                    <Badge
                      variant={
                        c.severity === "critical"
                          ? "red"
                          : c.severity === "high"
                            ? "amber"
                            : c.severity === "medium"
                              ? "blue"
                              : "slate"
                      }
                    >
                      {c.severity}
                    </Badge>
                    <Badge variant="slate">{c.conflict_type.replaceAll("_", " ")}</Badge>
                    {c.blocks_publishing && !c.is_resolved && (
                      <Badge variant="red">
                        <ShieldAlert className="w-3 h-3 mr-1" />
                        Blocks Publish
                      </Badge>
                    )}
                    <span className="text-slate-500">
                      Staffed: {c.assigned_staff} / {c.required_staff}
                    </span>
                  </div>
                  <p className="text-slate-700">{c.description}</p>
                  {c.suggested_resolution && (
                    <p className="text-blue-700 font-medium">
                      Resolution: {c.suggested_resolution}
                    </p>
                  )}
                </div>

                <div className="flex items-center gap-2 shrink-0 flex-wrap">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => explainMut.mutate(c)}
                  >
                    <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
                    Explain
                  </Button>
                  {c.brand_process_id && !c.is_resolved && (
                    <Button
                      size="sm"
                      variant="primary"
                      onClick={() => setBackupTarget(c)}
                    >
                      <UserPlus className="w-3.5 h-3.5" />
                      Find Backup
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant={c.is_resolved ? "secondary" : "ghost"}
                    onClick={() => resolveMut.mutate(c.id)}
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    {c.is_resolved ? "Reopen" : "Mark Resolved"}
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Explain Conflict Modal */}
      <Modal
        open={!!explainData}
        onClose={() => setExplainData(null)}
        title="Explain This Conflict"
        subtitle="Deterministic operational diagnosis & action guidance"
      >
        {explainData && (
          <div className="space-y-4 text-sm">
            <div className="p-4 rounded-lg bg-indigo-50/70 border border-indigo-200 text-slate-800 leading-relaxed">
              {explainData.explanation}
            </div>
            {explainData.suggested_resolution && (
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs">
                <strong className="text-slate-800">Recommended Action:</strong>{" "}
                <span className="text-slate-600">{explainData.suggested_resolution}</span>
              </div>
            )}
            <div className="flex justify-end gap-2">
              {explainData.conflict.brand_process_id && (
                <Button
                  onClick={() => {
                    const target = explainData.conflict;
                    setExplainData(null);
                    setBackupTarget(target);
                  }}
                >
                  <UserPlus className="w-4 h-4" /> Find Backup Candidates
                </Button>
              )}
              <Button variant="secondary" onClick={() => setExplainData(null)}>
                Close
              </Button>
            </div>
          </div>
        )}
      </Modal>

      {/* Backup Recommendation Modal */}
      <BackupModal
        open={!!backupTarget}
        onClose={() => setBackupTarget(null)}
        rosterId={backupTarget?.roster_run_id ?? null}
        targetDate={backupTarget?.conflict_date ?? ""}
        brandName={backupTarget?.brand_name ?? ""}
        processCode={backupTarget?.process_code ?? ""}
        brandProcessId={backupTarget?.brand_process_id ?? null}
        conflictId={backupTarget?.id ?? null}
      />
    </div>
  );
}
