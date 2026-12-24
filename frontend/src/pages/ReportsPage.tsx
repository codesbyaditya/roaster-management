import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, Printer } from "lucide-react";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid } from "recharts";
import { api } from "@/services/api";
import { Badge, Button, Card, CardHeader, PageHeader, Select } from "@/components/ui";
import { useToast } from "@/components/ToastProvider";

export function ReportsPage() {
  const toast = useToast();
  const [runId, setRunId] = useState<string>("");
  const { data: runs = [] } = useQuery({ queryKey: ["rosters"], queryFn: api.getRosters });
  const { data: report, isLoading } = useQuery({
    queryKey: ["workload-report", runId],
    queryFn: () => api.getWorkloadReport(runId ? Number(runId) : undefined),
  });

  const rows = report?.employee_workload || [];
  const activeRunId = runId ? Number(runId) : report?.roster_run?.id;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Operational Reports & Exports"
        description="Analyze employee working days, weekly-off fairness, hours utilization, and download CSV/Excel/PDF reports."
        actions={
          <div className="flex items-center gap-2 flex-wrap print:hidden">
            <Select value={runId} onChange={(e) => setRunId(e.target.value)}>
              <option value="">Latest Roster Run</option>
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  #{r.id} {r.name}
                </option>
              ))}
            </Select>
            {activeRunId && (
              <>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    api
                      .downloadExport(
                        api.getRosterExportUrl(activeRunId, "csv", "company"),
                        `roster_${activeRunId}.csv`
                      )
                      .catch((e: Error) => toast.error(e.message))
                  }
                >
                  <Download className="w-3.5 h-3.5" /> Roster CSV
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    api
                      .downloadExport(
                        api.getRosterExportUrl(activeRunId, "xlsx", "company"),
                        `roster_${activeRunId}.xlsx`
                      )
                      .catch((e: Error) => toast.error(e.message))
                  }
                >
                  <Download className="w-3.5 h-3.5" /> Roster Excel
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    api
                      .downloadExport(
                        api.getRosterExportUrl(activeRunId, "csv", "process"),
                        `coverage_${activeRunId}.csv`
                      )
                      .catch((e: Error) => toast.error(e.message))
                  }
                >
                  <Download className="w-3.5 h-3.5" /> Coverage CSV
                </Button>
                <Button variant="primary" size="sm" onClick={() => window.print()}>
                  <Printer className="w-3.5 h-3.5" /> Print / PDF
                </Button>
              </>
            )}
          </div>
        }
      />

      {isLoading ? (
        <div className="text-sm text-slate-500">Loading report...</div>
      ) : !report?.roster_run ? (
        <Card className="p-6 text-sm text-slate-500">No roster data available yet.</Card>
      ) : (
        <>
          <Card>
            <CardHeader
              title={`Working Days Distribution — ${report.roster_run.name}`}
              subtitle={`Overall coverage: ${report.roster_run.coverage_percentage}%`}
            />
            <div className="p-4 h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rows} margin={{ top: 8, right: 12, left: -16, bottom: 40 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis
                    dataKey="employee_code"
                    tick={{ fontSize: 10, fill: "#475569" }}
                    angle={-35}
                    textAnchor="end"
                    interval={0}
                  />
                  <YAxis tick={{ fontSize: 11, fill: "#475569" }} />
                  <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                  <Bar dataKey="working_days" name="Working Days" fill="#2563eb" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="weekly_off_days" name="Weekly Offs" fill="#94a3b8" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold uppercase text-slate-500">
                    <th className="py-3 px-4">Employee</th>
                    <th className="py-3 px-4">Pod</th>
                    <th className="py-3 px-4">Working Days</th>
                    <th className="py-3 px-4">Weekly Offs</th>
                    <th className="py-3 px-4">Not Required</th>
                    <th className="py-3 px-4">Leaves / Comp-Offs</th>
                    <th className="py-3 px-4">Holiday Offs</th>
                    <th className="py-3 px-4">Total Hours</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rows.map((r: any) => (
                    <tr key={r.employee_id} className="hover:bg-slate-50">
                      <td className="py-2.5 px-4 font-semibold text-slate-900">
                        {r.employee_name}{" "}
                        <span className="text-slate-400 font-normal">({r.employee_code})</span>
                      </td>
                      <td className="py-2.5 px-4">{r.pod_name || "—"}</td>
                      <td className="py-2.5 px-4">
                        <Badge variant="blue">{r.working_days}</Badge>
                      </td>
                      <td className="py-2.5 px-4">{r.weekly_off_days}</td>
                      <td className="py-2.5 px-4 text-slate-500">{r.not_required_days ?? 0}</td>
                      <td className="py-2.5 px-4">{r.leave_days}</td>
                      <td className="py-2.5 px-4">{r.holiday_days}</td>
                      <td className="py-2.5 px-4 font-semibold">{r.total_hours}h</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
