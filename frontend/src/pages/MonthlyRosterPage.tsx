import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Play,
  CheckCircle2,
  AlertTriangle,
  Wrench,
  GitCompare,
  Download,
  Printer,
  Send,
  ThumbsUp,
  ThumbsDown,
  UserPlus,
  ShieldCheck,
} from "lucide-react";
import { api } from "@/services/api";
import type { PlanComparison, RosterAssignment } from "@/types";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ConfirmModal,
  Input,
  Modal,
  PageHeader,
  Select,
} from "@/components/ui";
import { BackupModal } from "@/components/BackupModal";
import { useToast } from "@/components/ToastProvider";
import { useAuth } from "@/contexts/AuthContext";

const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

const STATUS_BADGE: Record<string, { label: string; cls: string }> = {
  working: { label: "W", cls: "bg-blue-50 text-blue-800 border-blue-200" },
  weekly_off: { label: "WO", cls: "bg-slate-100 text-slate-600 border-slate-200" },
  not_required: { label: "NR", cls: "bg-slate-50 text-slate-400 border-slate-200" },
  leave: { label: "LV", cls: "bg-amber-50 text-amber-800 border-amber-200" },
  comp_off: { label: "CO", cls: "bg-purple-50 text-purple-800 border-purple-200" },
  holiday_off: { label: "HO", cls: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  unavailable: { label: "UA", cls: "bg-rose-50 text-rose-700 border-rose-200" },
};

const WORKFLOW_BADGE: Record<string, "slate" | "blue" | "green" | "amber" | "red" | "purple"> = {
  draft: "slate",
  generated: "amber",
  validated: "blue",
  pending_approval: "purple",
  approved: "green",
  published: "green",
  rejected: "red",
};

export function MonthlyRosterPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const { user, hasRole } = useAuth();
  const isManager = hasRole("operations_manager");
  const isLeadOrManager = hasRole("operations_manager", "pod_lead");
  const isEmployeeOnly = user?.role === "employee";
  const now = new Date();
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [year, setYear] = useState(now.getFullYear());
  const [scopeType, setScopeType] = useState<"company" | "pod">("company");
  const [podId, setPodId] = useState<string>("");
  const [strategy, setStrategy] = useState<string>("max_coverage");
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);

  const [activeTab, setActiveTab] = useState<
    "company" | "pod" | "brand" | "process" | "employee" | "fairness" | "compare"
  >("company");
  const [filterPodId, setFilterPodId] = useState<string>("");
  const [filterBrandId, setFilterBrandId] = useState<string>("");
  const [filterProcessCode, setFilterProcessCode] = useState<string>("");
  const [selectedEmpId, setSelectedEmpId] = useState<string>("");

  const [editCell, setEditCell] = useState<RosterAssignment | null>(null);
  const [editStatus, setEditStatus] = useState("working");
  const [editEmpId, setEditEmpId] = useState<number>(0);
  const [editNote, setEditNote] = useState("");
  const [editError, setEditError] = useState("");

  const [rejectModalOpen, setRejectModalOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [publishConfirmOpen, setPublishConfirmOpen] = useState(false);
  const [comparePlans, setComparePlans] = useState<PlanComparison[] | null>(null);
  const [backupTarget, setBackupTarget] = useState<{
    date: string;
    brandName: string;
    processCode: string;
    brandProcessId: number;
    conflictId?: number;
  } | null>(null);

  const { data: pods = [] } = useQuery({ queryKey: ["pods"], queryFn: api.getPods });
  const { data: brands = [] } = useQuery({ queryKey: ["brands"], queryFn: () => api.getBrands() });
  const { data: processes = [] } = useQuery({ queryKey: ["processes"], queryFn: api.getProcesses });
  const { data: employees = [] } = useQuery({
    queryKey: ["employees"],
    queryFn: () => api.getEmployees({ status: "active" }),
  });
  const { data: runs = [] } = useQuery({ queryKey: ["rosters"], queryFn: api.getRosters });

  useEffect(() => {
    if (!selectedRunId && runs.length > 0) {
      setSelectedRunId(runs[0].id);
    }
  }, [runs, selectedRunId]);

  useEffect(() => {
    if (isEmployeeOnly && user?.employee_id) {
      setSelectedEmpId(String(user.employee_id));
      setActiveTab("employee");
    } else if (!selectedEmpId && employees.length > 0) {
      setSelectedEmpId(String(employees[0].id));
    }
  }, [employees, selectedEmpId, isEmployeeOnly, user]);

  const { data: rosterDetail, isLoading: detailLoading } = useQuery({
    queryKey: ["roster-detail", selectedRunId],
    queryFn: () => api.getRosterDetail(selectedRunId!),
    enabled: !!selectedRunId,
  });

  const invalidateAll = (runId?: number) => {
    qc.invalidateQueries({ queryKey: ["rosters"] });
    if (runId) qc.invalidateQueries({ queryKey: ["roster-detail", runId] });
    qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
    qc.invalidateQueries({ queryKey: ["conflicts"] });
    qc.invalidateQueries({ queryKey: ["notifications"] });
  };

  const generateMut = useMutation({
    mutationFn: (overrideStrat?: string) =>
      api.generateRoster({
        month,
        year,
        scope_type: scopeType,
        pod_id: scopeType === "pod" && podId ? Number(podId) : null,
        strategy: overrideStrat || strategy,
      }),
    onSuccess: (res) => {
      setSelectedRunId(res.id);
      if (activeTab === "compare") setActiveTab("company");
      toast.success(
        `Generated ${res.name} v${res.version} (${res.coverage_percentage}% coverage, ${res.gap_count} gaps).`
      );
      invalidateAll(res.id);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const compareMut = useMutation({
    mutationFn: () =>
      api.comparePlans({
        month,
        year,
        scope_type: scopeType,
        pod_id: scopeType === "pod" && podId ? Number(podId) : null,
      }),
    onSuccess: (plans) => {
      setComparePlans(plans);
      setActiveTab("compare");
      toast.info("Compared 3 alternative scheduling strategies.");
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const validateMut = useMutation({
    mutationFn: (id: number) => api.validateRoster(id),
    onSuccess: (res) => {
      toast.success(`Revalidated: ${res.coverage_percentage}% coverage, ${res.blocking_conflict_count} blocking conflicts.`);
      invalidateAll(res.id);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const repairMut = useMutation({
    mutationFn: (id: number) => api.repairRoster(id),
    onSuccess: (res) => {
      qc.setQueryData(["roster-detail", res.id], res);
      toast.success(`Targeted repair complete: ${res.coverage_percentage}% coverage, ${res.gap_count} remaining gaps.`);
      invalidateAll(res.id);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const submitApprovalMut = useMutation({
    mutationFn: (id: number) => api.submitApproval(id),
    onSuccess: (res) => {
      toast.success(`Submitted '${res.name}' for approval.`);
      invalidateAll(res.id);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const approveMut = useMutation({
    mutationFn: (id: number) => api.approveRoster(id),
    onSuccess: (res) => {
      toast.success(`Approved '${res.name}'. Ready to publish.`);
      invalidateAll(res.id);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const rejectMut = useMutation({
    mutationFn: ({ id, reason }: { id: number; reason: string }) => api.rejectRoster(id, reason),
    onSuccess: (res) => {
      setRejectModalOpen(false);
      setRejectReason("");
      toast.info(`Roster '${res.name}' rejected.`);
      invalidateAll(res.id);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const publishMut = useMutation({
    mutationFn: (id: number) => api.publishRoster(id),
    onSuccess: (res) => {
      setPublishConfirmOpen(false);
      toast.success(`Published '${res.name}' (v${res.version})!`);
      invalidateAll(res.id);
    },
    onError: (e: Error) => {
      setPublishConfirmOpen(false);
      toast.error(e.message);
    },
  });

  const editCellMut = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: any }) =>
      api.updateRosterAssignment(id, payload),
    onSuccess: () => {
      setEditCell(null);
      setEditError("");
      toast.success("Shift updated & roster revalidated.");
      invalidateAll(selectedRunId || undefined);
    },
    onError: (e: Error) => setEditError(e.message),
  });

  // Derived data for grid views
  const { daysInMonth, employeeRows } = useMemo(() => {
    if (!rosterDetail) return { daysInMonth: [] as string[], employeeRows: [] as any[] };
    const totalDays = new Date(rosterDetail.year, rosterDetail.month, 0).getDate();
    const dates: string[] = [];
    for (let d = 1; d <= totalDays; d++) {
      dates.push(
        `${rosterDetail.year}-${String(rosterDetail.month).padStart(2, "0")}-${String(d).padStart(2, "0")}`
      );
    }

    const byEmp = new Map<
      number,
      {
        employee_id: number;
        employee_code: string;
        employee_name: string;
        pod_id: number | null;
        pod_name: string | null;
        byDate: Map<string, RosterAssignment[]>;
      }
    >();

    for (const ra of rosterDetail.assignments) {
      if (filterPodId && String(ra.pod_id) !== filterPodId) continue;
      if (filterBrandId && ra.shift_status === "working" && String(ra.brand_id) !== filterBrandId) {
        continue;
      }
      if (filterProcessCode && ra.shift_status === "working" && ra.process_code !== filterProcessCode) {
        continue;
      }
      if (!byEmp.has(ra.employee_id)) {
        byEmp.set(ra.employee_id, {
          employee_id: ra.employee_id,
          employee_code: ra.employee_code,
          employee_name: ra.employee_name,
          pod_id: ra.pod_id,
          pod_name: ra.pod_name,
          byDate: new Map(),
        });
      }
      const empEntry = byEmp.get(ra.employee_id)!;
      if (!empEntry.byDate.has(ra.assignment_date)) {
        empEntry.byDate.set(ra.assignment_date, []);
      }
      empEntry.byDate.get(ra.assignment_date)!.push(ra);
    }

    return {
      daysInMonth: dates,
      employeeRows: Array.from(byEmp.values()).sort((a, b) =>
        a.employee_code.localeCompare(b.employee_code)
      ),
    };
  }, [rosterDetail, filterPodId, filterBrandId, filterProcessCode]);

  const selectedEmployeeObj = employees.find((e) => String(e.id) === selectedEmpId);
  const selectedEmployeeRoster = useMemo(() => {
    if (!rosterDetail || !selectedEmpId) return [];
    const empRow = rosterDetail.assignments.filter((a) => String(a.employee_id) === selectedEmpId);
    const byDate = new Map<string, RosterAssignment[]>();
    for (const r of empRow) {
      if (!byDate.has(r.assignment_date)) byDate.set(r.assignment_date, []);
      byDate.get(r.assignment_date)!.push(r);
    }
    return daysInMonth.map((d) => ({ date: d, entries: byDate.get(d) || [] }));
  }, [rosterDetail, selectedEmpId, daysInMonth]);

  const hasBlocking = (rosterDetail?.blocking_conflict_count ?? 0) > 0;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Monthly Roster & Planning Workbench"
        description="Generate, compare, repair, validate, approve, publish, and export monthly rosters."
        actions={
          rosterDetail && (
            <div className="flex items-center gap-2 flex-wrap print:hidden">
              <Button
                variant="secondary"
                size="sm"
                onClick={() =>
                  api
                    .downloadExport(
                      api.getRosterExportUrl(
                        rosterDetail.id,
                        "csv",
                        activeTab === "process" ? "process" : activeTab === "brand" ? "brand" : "company",
                        { pod_id: filterPodId, brand_id: filterBrandId }
                      ),
                      `roster_${rosterDetail.year}_${rosterDetail.month}.csv`
                    )
                    .catch((e: Error) => toast.error(e.message))
                }
              >
                <Download className="w-3.5 h-3.5" /> CSV
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() =>
                  api
                    .downloadExport(
                      api.getRosterExportUrl(
                        rosterDetail.id,
                        "xlsx",
                        activeTab === "process" ? "process" : "company",
                        { pod_id: filterPodId, brand_id: filterBrandId }
                      ),
                      `roster_${rosterDetail.year}_${rosterDetail.month}.xlsx`
                    )
                    .catch((e: Error) => toast.error(e.message))
                }
              >
                <Download className="w-3.5 h-3.5" /> Excel
              </Button>
              <Button variant="secondary" size="sm" onClick={() => window.print()}>
                <Printer className="w-3.5 h-3.5" /> Print / PDF
              </Button>
            </div>
          )
        }
      />

      {/* Generator & Strategy Bar */}
      <Card className="p-4 print:hidden">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-7 gap-3 items-end">
          <Select label="Month" value={month} onChange={(e) => setMonth(Number(e.target.value))}>
            {MONTHS.map((m, i) => (
              <option key={m} value={i + 1}>
                {m}
              </option>
            ))}
          </Select>

          <Select label="Year" value={year} onChange={(e) => setYear(Number(e.target.value))}>
            {[2025, 2026, 2027].map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </Select>

          <Select
            label="Scope"
            value={scopeType}
            onChange={(e) => setScopeType(e.target.value as "company" | "pod")}
          >
            <option value="company">Company-Wide</option>
            <option value="pod">Pod-Specific</option>
          </Select>

          {scopeType === "pod" ? (
            <Select label="Target Pod" value={podId} onChange={(e) => setPodId(e.target.value)}>
              <option value="">Select Pod...</option>
              {pods.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          ) : (
            <Select
              label="Strategy"
              value={strategy}
              onChange={(e) => setStrategy(e.target.value)}
            >
              <option value="max_coverage">Plan A: Max Coverage</option>
              <option value="weekly_off_fairness">Plan B: Weekly-Off Fairness</option>
              <option value="balanced_preferences">Plan C: Balanced Preferences</option>
            </Select>
          )}

          <Select
            label="Version / Run"
            value={selectedRunId || ""}
            onChange={(e) => setSelectedRunId(Number(e.target.value))}
          >
            {runs.map((r) => (
              <option key={r.id} value={r.id}>
                v{r.version} • {r.name} ({r.coverage_percentage}%)
              </option>
            ))}
          </Select>

          {isManager && (
            <Button
              onClick={() => generateMut.mutate(undefined)}
              disabled={generateMut.isPending || (scopeType === "pod" && !podId)}
            >
              <Play className="w-4 h-4" />
              {generateMut.isPending ? "Generating..." : "Generate"}
            </Button>
          )}

          {isLeadOrManager && (
            <Button
              variant="secondary"
              onClick={() => compareMut.mutate()}
              disabled={compareMut.isPending || (scopeType === "pod" && !podId)}
            >
              <GitCompare className="w-4 h-4" />
              {compareMut.isPending ? "Comparing..." : "Compare Plans"}
            </Button>
          )}
        </div>
      </Card>

      {detailLoading && <div className="text-sm text-slate-500">Loading roster details...</div>}

      {rosterDetail && (
        <>
          {/* Approval Lifecycle & Action Bar */}
          <Card className="p-4 print:hidden">
            <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
              <div className="flex items-center gap-3 flex-wrap">
                <Badge variant={WORKFLOW_BADGE[rosterDetail.status] || "slate"}>
                  Status: {rosterDetail.status.replace("_", " ").toUpperCase()}
                </Badge>
                <span className="text-xs text-slate-600">
                  Version <strong>v{rosterDetail.version}</strong> • Coverage:{" "}
                  <strong>{rosterDetail.coverage_percentage}%</strong> ({rosterDetail.total_covered_slots}/
                  {rosterDetail.total_required_slots}) • Blocking Conflicts:{" "}
                  <strong className={hasBlocking ? "text-rose-600" : "text-emerald-600"}>
                    {rosterDetail.blocking_conflict_count}
                  </strong>
                </span>
                {rosterDetail.rejection_reason && (
                  <span className="text-xs text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                    Rejected: {rosterDetail.rejection_reason}
                  </span>
                )}
              </div>

              {isLeadOrManager && (
                <div className="flex items-center gap-2 flex-wrap">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => validateMut.mutate(rosterDetail.id)}
                    disabled={validateMut.isPending}
                  >
                    <ShieldCheck className="w-3.5 h-3.5" /> Revalidate
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => repairMut.mutate(rosterDetail.id)}
                    disabled={repairMut.isPending}
                  >
                    <Wrench className="w-3.5 h-3.5 text-blue-600" /> Targeted Repair
                  </Button>
                  {rosterDetail.status !== "published" && (
                    <>
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={hasBlocking || submitApprovalMut.isPending}
                        onClick={() => submitApprovalMut.mutate(rosterDetail.id)}
                        title={hasBlocking ? "Resolve blocking conflicts first" : "Submit for Pod Lead approval"}
                      >
                        <Send className="w-3.5 h-3.5" /> Submit Approval
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={hasBlocking || approveMut.isPending}
                        onClick={() => approveMut.mutate(rosterDetail.id)}
                      >
                        <ThumbsUp className="w-3.5 h-3.5 text-emerald-600" /> Approve
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setRejectModalOpen(true)}
                      >
                        <ThumbsDown className="w-3.5 h-3.5 text-rose-600" /> Reject
                      </Button>
                      {isManager && (
                        <Button
                          size="sm"
                          disabled={hasBlocking || publishMut.isPending}
                          onClick={() => setPublishConfirmOpen(true)}
                          title={hasBlocking ? "Invalid rosters with blocking conflicts cannot be published" : "Publish Roster"}
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" /> Publish
                        </Button>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
            {hasBlocking && (
              <div className="mt-3 px-3 py-2 rounded bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-center justify-between gap-2">
                <span>
                  Publishing &amp; Approval are blocked: {rosterDetail.blocking_conflict_count}{" "}
                  unresolved blocking conflict(s) remain. Use <strong>Targeted Repair</strong> or{" "}
                  <strong>Find Backup</strong> below.
                </span>
              </div>
            )}
          </Card>

          {/* 7 View Tabs */}
          <div className="flex flex-wrap items-center justify-between gap-3 print:hidden">
            <div className="inline-flex flex-wrap rounded-lg border border-slate-200 bg-white p-1 gap-0.5">
              {[
                { id: "company", label: "Company-wide" },
                { id: "pod", label: "Pod-wise" },
                { id: "brand", label: "Brand-wise" },
                { id: "process", label: "Process-wise" },
                { id: "employee", label: "Employee-wise" },
                { id: "fairness", label: "Fairness Summary" },
                { id: "compare", label: "Compare Plans" },
              ].map((t) => (
                <button
                  key={t.id}
                  onClick={() => setActiveTab(t.id as any)}
                  className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
                    activeTab === t.id
                      ? "bg-blue-600 text-white"
                      : "text-slate-600 hover:bg-slate-100"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            {activeTab === "company" && (
              <div className="flex items-center gap-2 flex-wrap">
                <Select value={filterPodId} onChange={(e) => setFilterPodId(e.target.value)}>
                  <option value="">All Pods</option>
                  {pods.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </Select>
                <Select value={filterBrandId} onChange={(e) => setFilterBrandId(e.target.value)}>
                  <option value="">All Brands</option>
                  {brands.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </Select>
                <Select
                  value={filterProcessCode}
                  onChange={(e) => setFilterProcessCode(e.target.value)}
                >
                  <option value="">All Processes</option>
                  {processes.map((pr) => (
                    <option key={pr.id} value={pr.code}>
                      {pr.code}
                    </option>
                  ))}
                </Select>
              </div>
            )}
          </div>

          {/* VIEW 1: COMPANY-WIDE GRID (Screen) */}
          {activeTab === "company" && (
            <Card className="overflow-hidden print:hidden">
              <CardHeader
                title={`${MONTHS[rosterDetail.month - 1]} ${rosterDetail.year} Company-Wide Schedule`}
                subtitle="W = Working, WO = Weekly Off, NR = Not Required / Standby, LV = Leave, CO = Comp-Off, HO = Public Holiday. Click any cell to edit."
              />
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-[11px]">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <th className="py-2.5 px-3 sticky left-0 bg-slate-50 z-10 min-w-[180px] border-r border-slate-200">
                        Employee / Pod
                      </th>
                      {daysInMonth.map((d) => {
                        const dt = new Date(`${d}T00:00:00`);
                        const isSun = dt.getDay() === 0;
                        return (
                          <th
                            key={d}
                            className={`py-2 px-1 text-center min-w-[56px] border-r border-slate-100 ${
                              isSun ? "bg-amber-50/70 text-amber-800" : ""
                            }`}
                          >
                            <div className="font-bold">{d.slice(8)}</div>
                            <div className="text-[9px] uppercase">
                              {dt.toLocaleDateString("en-US", { weekday: "short" })}
                            </div>
                          </th>
                        );
                      })}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {employeeRows.map((emp) => (
                      <tr key={emp.employee_id} className="hover:bg-slate-50/60">
                        <td className="py-2 px-3 sticky left-0 bg-white z-10 border-r border-slate-200">
                          <button
                            onClick={() => {
                              setSelectedEmpId(String(emp.employee_id));
                              setActiveTab("employee");
                            }}
                            className="font-semibold text-blue-700 hover:underline text-left block truncate"
                          >
                            {emp.employee_name}
                          </button>
                          <div className="text-[10px] text-slate-500">
                            {emp.employee_code} • {emp.pod_name || "No Pod"}
                          </div>
                        </td>
                        {daysInMonth.map((d) => {
                          const cellRows = emp.byDate.get(d) || [];
                          const first = cellRows[0];
                          if (!first) {
                            return (
                              <td
                                key={d}
                                className="p-1 text-center border-r border-slate-100 text-slate-300"
                              >
                                NR
                              </td>
                            );
                          }
                          const st = STATUS_BADGE[first.shift_status] || STATUS_BADGE.working;
                          const label =
                            first.shift_status === "working"
                              ? cellRows
                                  .map((c: RosterAssignment) =>
                                    `${c.brand_name?.split(" ")[0] || ""}:${c.process_code || ""}`
                                  )
                                  .join(", ")
                              : st.label;

                          return (
                            <td
                              key={d}
                              className="p-1 border-r border-slate-100 text-center align-middle"
                            >
                              <button
                                onClick={() => {
                                  setEditCell(first);
                                  setEditStatus(first.shift_status);
                                  setEditEmpId(first.employee_id);
                                  setEditNote(first.notes || "");
                                  setEditError("");
                                }}
                                title={`${first.employee_name} on ${d}: ${label}`}
                                className={`w-full px-1 py-1 rounded border text-[10px] font-medium truncate max-w-[76px] ${st.cls} ${
                                  first.is_manual_override ? "ring-1 ring-blue-500" : ""
                                }`}
                              >
                                {label}
                              </button>
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {/* VIEW 2: POD-WISE */}
          {activeTab === "pod" && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {pods.map((pod) => {
                const podEmpIds = new Set(pod.employees.map((e) => e.id));
                const podBrandIds = new Set(
                  brands.filter((b) => b.pod_id === pod.id).map((b) => b.id)
                );
                const podConflicts = rosterDetail.conflicts.filter(
                  (c) => (c.brand_id && podBrandIds.has(c.brand_id)) && !c.is_resolved && c.blocks_publishing
                );
                const podFairness = rosterDetail.fairness_summary.filter((f: any) =>
                  podEmpIds.has(f.employee_id)
                );
                return (
                  <Card key={pod.id} className="overflow-hidden">
                    <CardHeader
                      title={`${pod.name} (${pod.code})`}
                      subtitle={`Lead: ${pod.lead_employee?.full_name || "Unassigned"} • ${pod.brand_count} brands • ${podConflicts.length} blocking conflicts`}
                    />
                    <div className="p-4 space-y-3 text-xs">
                      <div className="flex flex-wrap gap-1.5">
                        {brands
                          .filter((b) => b.pod_id === pod.id)
                          .map((b) => (
                            <Badge key={b.id} variant="blue">
                              {b.name}
                            </Badge>
                          ))}
                      </div>
                      <div className="border border-slate-200 rounded-md overflow-hidden">
                        <table className="w-full text-left border-collapse">
                          <thead>
                            <tr className="bg-slate-50 border-b border-slate-200 text-[10px] uppercase text-slate-500">
                              <th className="py-2 px-3">Employee</th>
                              <th className="py-2 px-3">Work</th>
                              <th className="py-2 px-3">Offs</th>
                              <th className="py-2 px-3">Leaves</th>
                              <th className="py-2 px-3">Hours</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {podFairness.map((f: any) => (
                              <tr key={f.employee_id}>
                                <td className="py-2 px-3 font-medium text-slate-900">
                                  {f.employee_name}
                                </td>
                                <td className="py-2 px-3">{f.working_days}d</td>
                                <td className="py-2 px-3">{f.weekly_off_days}d</td>
                                <td className="py-2 px-3">{f.leave_days}d</td>
                                <td className="py-2 px-3 font-semibold">{f.total_hours}h</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </Card>
                );
              })}
            </div>
          )}

          {/* VIEW 3: BRAND-WISE */}
          {activeTab === "brand" && (
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
              {brands.map((brand) => {
                const covRows = rosterDetail.coverage_breakdown.filter(
                  (r) => r.brand_id === brand.id
                );
                const brandConflicts = rosterDetail.conflicts.filter(
                  (c) => c.brand_id === brand.id && !c.is_resolved && c.blocks_publishing
                );
                return (
                  <Card key={brand.id} className="overflow-hidden">
                    <CardHeader
                      title={`${brand.name} (${brand.code})`}
                      subtitle={`${brand.pod?.name || "Unassigned"} • ${brand.is_single_resource ? "Single-Resource" : "Multi-Resource"} • ${brand.assigned_employee_count} employee(s)`}
                      action={
                        <Badge variant={brandConflicts.length > 0 ? "red" : "green"}>
                          {brandConflicts.length > 0
                            ? `${brandConflicts.length} Gap(s)`
                            : "100% Healthy"}
                        </Badge>
                      }
                    />
                    <div className="p-4 space-y-3 text-xs">
                      <div className="space-y-2">
                        {covRows.map((cr) => {
                          const bp = brand.brand_processes.find((x) => x.id === cr.brand_process_id);
                          return (
                            <div
                              key={cr.brand_process_id}
                              className="p-2.5 rounded border border-slate-200 bg-slate-50/50 flex items-center justify-between gap-2"
                            >
                              <div>
                                <div className="font-semibold text-slate-800">
                                  <Badge variant="blue">{cr.process_code}</Badge> {cr.process_name}
                                </div>
                                <div className="text-[11px] text-slate-500 mt-0.5">
                                  Calendar: {bp?.working_rule?.operating_mode.replaceAll("_", " ")} •
                                  Staffing: {cr.covered_slots}/{cr.required_slots} slots ({cr.operating_days} days)
                                </div>
                                <div className="text-[11px] text-slate-600 mt-0.5">
                                  Assigned: {bp?.assigned_employees.map((e) => e.full_name).join(", ") || "None"}
                                </div>
                              </div>
                              <Badge variant={cr.gap_slots > 0 ? "red" : "green"}>
                                {cr.coverage_percentage}%
                              </Badge>
                            </div>
                          );
                        })}
                      </div>
                      {brandConflicts.length > 0 && (
                        <div className="space-y-1.5 pt-2 border-t border-slate-100">
                          {brandConflicts.slice(0, 3).map((c) => (
                            <div
                              key={c.id}
                              className="flex items-center justify-between gap-2 bg-rose-50 border border-rose-200 rounded px-2.5 py-1.5"
                            >
                              <span className="text-rose-800 truncate">{c.description}</span>
                              {c.brand_process_id && (
                                <Button
                                  size="sm"
                                  onClick={() =>
                                    setBackupTarget({
                                      date: c.conflict_date,
                                      brandName: brand.name,
                                      processCode: c.process_code || "",
                                      brandProcessId: c.brand_process_id!,
                                      conflictId: c.id,
                                    })
                                  }
                                >
                                  <UserPlus className="w-3 h-3" /> Backup
                                </Button>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </Card>
                );
              })}
            </div>
          )}

          {/* VIEW 4: PROCESS-WISE COVERAGE */}
          {activeTab === "process" && (
            <Card className="overflow-hidden">
              <CardHeader
                title="Process-Wise Coverage & Staffing"
                subtitle="Required vs covered staffing across all brand-process queues"
              />
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold uppercase text-slate-500">
                      <th className="py-3 px-4">Process</th>
                      <th className="py-3 px-4">Brand</th>
                      <th className="py-3 px-4">Operating Days</th>
                      <th className="py-3 px-4">Required Slots</th>
                      <th className="py-3 px-4">Covered Slots</th>
                      <th className="py-3 px-4">Gap Slots</th>
                      <th className="py-3 px-4">Coverage %</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {rosterDetail.coverage_breakdown.map((row) => (
                      <tr key={row.brand_process_id} className="hover:bg-slate-50">
                        <td className="py-2.5 px-4">
                          <Badge variant="blue">{row.process_code}</Badge> {row.process_name}
                        </td>
                        <td className="py-2.5 px-4 font-semibold text-slate-900">
                          {row.brand_name}
                        </td>
                        <td className="py-2.5 px-4">{row.operating_days}</td>
                        <td className="py-2.5 px-4">{row.required_slots}</td>
                        <td className="py-2.5 px-4 font-medium">{row.covered_slots}</td>
                        <td className="py-2.5 px-4">
                          <Badge variant={row.gap_slots > 0 ? "red" : "green"}>
                            {row.gap_slots}
                          </Badge>
                        </td>
                        <td className="py-2.5 px-4 font-semibold">{row.coverage_percentage}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {/* VIEW 5: EMPLOYEE-WISE VIEW */}
          {activeTab === "employee" && (
            <Card className="p-5 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    Individual Employee Monthly Schedule
                  </h3>
                  <p className="text-xs text-slate-500">
                    Inspect working days, weekly offs, public holidays, approved leaves, and comp-offs
                  </p>
                </div>
                <div className="print:hidden">
                  <Select
                    value={selectedEmpId}
                    onChange={(e) => setSelectedEmpId(e.target.value)}
                  >
                    {employees.map((e) => (
                      <option key={e.id} value={e.id}>
                        {e.full_name} ({e.employee_code})
                      </option>
                    ))}
                  </Select>
                </div>
              </div>

              {selectedEmployeeObj && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-slate-50 p-3.5 rounded-lg border border-slate-200 text-xs">
                  <div>
                    <span className="text-slate-500">Pod:</span>{" "}
                    <strong>{selectedEmployeeObj.pod?.name || "Unassigned"}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Preferred Off:</span>{" "}
                    <strong className="capitalize">{selectedEmployeeObj.weekly_off_preference}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Eligible:</span>{" "}
                    <strong>
                      {selectedEmployeeObj.eligible_processes.map((p) => p.code).join(", ")}
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Assigned Brands:</span>{" "}
                    <strong>{selectedEmployeeObj.assigned_brand_count}</strong>
                  </div>
                </div>
              )}

              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 print:grid-cols-7 gap-2">
                {selectedEmployeeRoster.map(({ date, entries }) => {
                  const first = entries[0];
                  const st = first
                    ? STATUS_BADGE[first.shift_status] || STATUS_BADGE.working
                    : { label: "NR", cls: "bg-slate-50 text-slate-400 border-slate-200" };
                  return (
                    <div
                      key={date}
                      className={`p-2.5 rounded-lg border text-xs space-y-1 ${st.cls}`}
                    >
                      <div className="flex items-center justify-between font-semibold">
                        <span>{date.slice(5)}</span>
                        <span>{st.label}</span>
                      </div>
                      <div className="text-[11px] leading-tight">
                        {first?.shift_status === "working"
                          ? entries.map((e) => `${e.brand_name} (${e.process_code})`).join(", ")
                          : first?.shift_status.replace("_", " ") || "Not required"}
                      </div>
                    </div>
                  );
                })}
              </div>
            </Card>
          )}

          {/* VIEW 6: FAIRNESS SUMMARY */}
          {activeTab === "fairness" && (
            <Card className="overflow-hidden">
              <CardHeader
                title="Employee Workload & Fairness Summary"
                subtitle="Monthly working days, weekly offs, leave/comp-off counts, and load distribution flags"
              />
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold uppercase text-slate-500">
                      <th className="py-3 px-4">Employee</th>
                      <th className="py-3 px-4">Pod</th>
                      <th className="py-3 px-4">Working Days</th>
                      <th className="py-3 px-4">Weekly Offs</th>
                      <th className="py-3 px-4">Not Required</th>
                      <th className="py-3 px-4">Leaves</th>
                      <th className="py-3 px-4">Comp-Offs</th>
                      <th className="py-3 px-4">Holidays</th>
                      <th className="py-3 px-4">Total Hours</th>
                      <th className="py-3 px-4">Distribution</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {rosterDetail.fairness_summary.map((f: any) => (
                      <tr key={f.employee_id} className="hover:bg-slate-50">
                        <td className="py-2.5 px-4 font-semibold text-slate-900">
                          {f.employee_name}{" "}
                          <span className="text-slate-400 font-normal">({f.employee_code})</span>
                        </td>
                        <td className="py-2.5 px-4">{f.pod_name}</td>
                        <td className="py-2.5 px-4 font-bold">{f.working_days}</td>
                        <td className="py-2.5 px-4">{f.weekly_off_days}</td>
                        <td className="py-2.5 px-4 text-slate-500">{f.not_required_days ?? 0}</td>
                        <td className="py-2.5 px-4">{f.leave_days}</td>
                        <td className="py-2.5 px-4">{f.comp_off_days}</td>
                        <td className="py-2.5 px-4">{f.holiday_days}</td>
                        <td className="py-2.5 px-4">{f.total_hours}h</td>
                        <td className="py-2.5 px-4">
                          <Badge
                            variant={
                              f.load_flag === "high_load"
                                ? "amber"
                                : f.load_flag === "low_load"
                                  ? "slate"
                                  : "green"
                            }
                          >
                            {f.load_flag.replace("_", " ")}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {/* VIEW 7: COMPARE ALTERNATIVE ROSTER PLANS */}
          {activeTab === "compare" && (
            <div className="space-y-4">
              {!comparePlans ? (
                <Card className="p-8 text-center space-y-3">
                  <p className="text-sm text-slate-600">
                    Evaluate three scheduling strategies side-by-side for {MONTHS[month - 1]} {year}.
                  </p>
                  <Button onClick={() => compareMut.mutate()} disabled={compareMut.isPending}>
                    <GitCompare className="w-4 h-4" />
                    {compareMut.isPending ? "Evaluating Plans..." : "Run Plan Comparison"}
                  </Button>
                </Card>
              ) : (
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                  {comparePlans.map((plan) => (
                    <Card key={plan.strategy} className="p-5 flex flex-col justify-between space-y-4">
                      <div className="space-y-3">
                        <div className="flex items-start justify-between gap-2">
                          <h3 className="font-semibold text-slate-900 text-sm">{plan.label}</h3>
                          <Badge variant={plan.eligible_for_approval ? "green" : "amber"}>
                            {plan.eligible_for_approval ? "Valid" : "Has Gaps"}
                          </Badge>
                        </div>
                        <p className="text-xs text-slate-500">{plan.description}</p>

                        <div className="grid grid-cols-2 gap-2 text-xs bg-slate-50 p-3 rounded-lg border border-slate-200">
                          <div>
                            <span className="text-slate-500">Coverage:</span>{" "}
                            <strong className="text-slate-900">{plan.coverage_percentage}%</strong>
                          </div>
                          <div>
                            <span className="text-slate-500">Critical Conflicts:</span>{" "}
                            <strong className={plan.critical_conflicts > 0 ? "text-rose-600" : "text-emerald-600"}>
                              {plan.critical_conflicts}
                            </strong>
                          </div>
                          <div>
                            <span className="text-slate-500">Other Conflicts:</span>{" "}
                            <strong>{plan.other_conflicts}</strong>
                          </div>
                          <div>
                            <span className="text-slate-500">Pref Violations:</span>{" "}
                            <strong>{plan.preference_violations}</strong>
                          </div>
                          <div>
                            <span className="text-slate-500">Weekly-Off Spread:</span>{" "}
                            <strong>{plan.weekly_off_spread} days</strong>
                          </div>
                          <div>
                            <span className="text-slate-500">Avg Work Days:</span>{" "}
                            <strong>{plan.avg_working_days}d</strong>
                          </div>
                        </div>
                        <div className="text-[11px] font-medium text-slate-600">
                          {plan.validation_status}
                        </div>
                      </div>

                      <Button
                        onClick={() => generateMut.mutate(plan.strategy)}
                        disabled={generateMut.isPending}
                      >
                        <Play className="w-3.5 h-3.5" /> Generate Using This Plan
                      </Button>
                    </Card>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* FULL-MONTH LANDSCAPE PRINT LAYOUT (All 1..31 Days, zero horizontal clipping) */}
          {activeTab !== "employee" && (
            <div className="hidden print:block space-y-6">
              {[
                { title: `Days 1–16`, slice: daysInMonth.slice(0, 16), pageBreak: false },
                { title: `Days 17–${daysInMonth.length}`, slice: daysInMonth.slice(16), pageBreak: true },
              ]
                .filter((blk) => blk.slice.length > 0)
                .map((blk) => (
                  <div
                    key={blk.title}
                    style={blk.pageBreak ? { breakBefore: "page" } : undefined}
                    className="space-y-2"
                  >
                    <div className="flex items-center justify-between border-b border-slate-300 pb-1.5">
                      <div>
                        <h2 className="text-sm font-bold text-slate-900">
                          {rosterDetail.name} ({blk.title})
                        </h2>
                        <p className="text-[10px] text-slate-600">
                          Status: {rosterDetail.status.toUpperCase()} • Version: v{rosterDetail.version} • Coverage: {rosterDetail.coverage_percentage}% ({rosterDetail.total_covered_slots}/{rosterDetail.total_required_slots}) • Blocking Conflicts: {rosterDetail.blocking_conflict_count}
                        </p>
                      </div>
                      <div className="text-[9px] text-slate-500">
                        W = Working • WO = Weekly Off • NR = Standby • LV = Leave • CO = Comp-Off • HO = Holiday
                      </div>
                    </div>
                    <table className="w-full text-left border-collapse text-[8.5px]">
                      <thead>
                        <tr className="bg-slate-100 border border-slate-300">
                          <th className="py-1 px-1.5 border border-slate-300 w-[130px]">Employee</th>
                          {blk.slice.map((d) => {
                            const dt = new Date(`${d}T00:00:00`);
                            return (
                              <th
                                key={d}
                                className="py-1 px-0.5 text-center border border-slate-300"
                              >
                                <div className="font-bold">{d.slice(8)}</div>
                                <div className="text-[7px] uppercase">
                                  {dt.toLocaleDateString("en-US", { weekday: "short" })}
                                </div>
                              </th>
                            );
                          })}
                        </tr>
                      </thead>
                      <tbody>
                        {employeeRows.map((emp) => (
                          <tr key={emp.employee_id} style={{ breakInside: "avoid" }}>
                            <td className="py-1 px-1.5 border border-slate-300 font-medium">
                              <div>{emp.employee_name}</div>
                              <div className="text-[7px] text-slate-500">{emp.employee_code}</div>
                            </td>
                            {blk.slice.map((d) => {
                              const cellRows = emp.byDate.get(d) || [];
                              const first = cellRows[0];
                              const st = first
                                ? STATUS_BADGE[first.shift_status] || STATUS_BADGE.working
                                : STATUS_BADGE.not_required;
                              const label =
                                first?.shift_status === "working"
                                  ? cellRows
                                      .map((c: RosterAssignment) =>
                                        `${c.brand_name?.split(" ")[0] || ""}:${c.process_code || ""}`
                                      )
                                      .join(", ")
                                  : st.label;
                              return (
                                <td
                                  key={d}
                                  className={`py-1 px-0.5 text-center border border-slate-300 ${st.cls}`}
                                >
                                  {label}
                                </td>
                              );
                            })}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ))}
            </div>
          )}

          {/* Blocking & Open Conflicts Panel */}
          {rosterDetail.conflicts.filter((c) => !c.is_resolved && c.blocks_publishing).length > 0 && (
            <Card className="print:hidden">
              <CardHeader
                title={`Blocking Conflicts & Coverage Gaps (${rosterDetail.conflicts.filter((c) => !c.is_resolved && c.blocks_publishing).length})`}
                subtitle="Click 'Find Backup' to resolve gaps without rebuilding unaffected assignments"
              />
              <div className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
                {rosterDetail.conflicts
                  .filter((c) => !c.is_resolved && c.blocks_publishing)
                  .map((c) => (
                    <div
                      key={c.id}
                      className="p-3.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 text-xs"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <AlertTriangle className="w-3.5 h-3.5 text-rose-600" />
                          <span className="font-semibold text-slate-900">
                            {c.conflict_date} • {c.brand_name || "Schedule"}{" "}
                            {c.process_code ? `(${c.process_code})` : ""}
                          </span>
                          <Badge variant={c.severity === "critical" ? "red" : "amber"}>
                            {c.severity}
                          </Badge>
                        </div>
                        <p className="text-slate-600">{c.description}</p>
                        {c.suggested_resolution && (
                          <p className="text-blue-700 font-medium">{c.suggested_resolution}</p>
                        )}
                      </div>
                      {c.brand_process_id && (
                        <Button
                          size="sm"
                          onClick={() =>
                            setBackupTarget({
                              date: c.conflict_date,
                              brandName: c.brand_name || "Brand",
                              processCode: c.process_code || "",
                              brandProcessId: c.brand_process_id!,
                              conflictId: c.id,
                            })
                          }
                        >
                          <UserPlus className="w-3.5 h-3.5" /> Find Backup
                        </Button>
                      )}
                    </div>
                  ))}
              </div>
            </Card>
          )}
        </>
      )}

      {/* Manual Edit Cell Modal */}
      <Modal
        open={!!editCell}
        onClose={() => setEditCell(null)}
        title={`Edit Schedule Cell (${editCell?.assignment_date})`}
        subtitle="Manual edits trigger validation and re-check all roster conflicts"
      >
        {editCell && (
          <div className="space-y-4">
            {editError && (
              <div className="p-2.5 text-xs bg-rose-50 text-rose-700 border border-rose-200 rounded">
                {editError}
              </div>
            )}
            <div className="text-xs bg-slate-50 p-3 rounded border border-slate-200">
              <strong>Queue:</strong>{" "}
              {editCell.brand_name
                ? `${editCell.brand_name} (${editCell.process_code})`
                : "Rest / Off Entry"}
            </div>
            <Select
              label="Assigned Employee"
              value={editEmpId}
              onChange={(e) => setEditEmpId(Number(e.target.value))}
            >
              {employees.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.full_name} ({e.employee_code})
                </option>
              ))}
            </Select>
            <Select
              label="Shift Status"
              value={editStatus}
              onChange={(e) => setEditStatus(e.target.value)}
            >
              <option value="working">Working</option>
              <option value="weekly_off">Weekly Off</option>
              <option value="not_required">Not Required / Standby</option>
              <option value="leave">Approved Leave</option>
              <option value="comp_off">Comp-Off</option>
              <option value="holiday_off">Public Holiday Off</option>
              <option value="unavailable">Unavailable</option>
            </Select>
            <Input
              label="Manager Reason / Note"
              value={editNote}
              onChange={(e) => setEditNote(e.target.value)}
            />
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setEditCell(null)}>
                Cancel
              </Button>
              <Button
                disabled={editCellMut.isPending}
                onClick={() =>
                  editCellMut.mutate({
                    id: editCell.id,
                    payload: {
                      employee_id: editEmpId,
                      shift_status: editStatus,
                      notes: editNote || undefined,
                    },
                  })
                }
              >
                Save &amp; Revalidate
              </Button>
            </div>
          </div>
        )}
      </Modal>

      {/* Reject Roster Modal */}
      <Modal
        open={rejectModalOpen}
        onClose={() => setRejectModalOpen(false)}
        title="Reject Roster"
        subtitle="Provide a reason so the operations team knows what needs adjustment"
      >
        <div className="space-y-4">
          <Input
            label="Rejection Reason"
            required
            placeholder="e.g., Sunday distribution needs rotation for Pod Alpha"
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setRejectModalOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={!rejectReason.trim() || rejectMut.isPending}
              onClick={() =>
                rosterDetail &&
                rejectMut.mutate({ id: rosterDetail.id, reason: rejectReason.trim() })
              }
            >
              Confirm Rejection
            </Button>
          </div>
        </div>
      </Modal>

      {/* Publish Confirmation Dialog */}
      <ConfirmModal
        open={publishConfirmOpen}
        onClose={() => setPublishConfirmOpen(false)}
        onConfirm={() => rosterDetail && publishMut.mutate(rosterDetail.id)}
        title="Publish Monthly Roster"
        message={`Publish '${rosterDetail?.name}' (v${rosterDetail?.version})? This marks the schedule live for all pods and employees.`}
        confirmLabel="Publish Roster"
        variant="primary"
        isPending={publishMut.isPending}
      />

      {/* Backup Recommendation Modal */}
      <BackupModal
        open={!!backupTarget}
        onClose={() => setBackupTarget(null)}
        rosterId={rosterDetail?.id ?? null}
        targetDate={backupTarget?.date ?? ""}
        brandName={backupTarget?.brandName ?? ""}
        processCode={backupTarget?.processCode ?? ""}
        brandProcessId={backupTarget?.brandProcessId ?? null}
        conflictId={backupTarget?.conflictId ?? null}
      />
    </div>
  );
}
