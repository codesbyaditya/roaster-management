import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  Users,
  Store,
  Workflow,
  Layers,
  UserCheck,
  CalendarOff,
  ShieldAlert,
  TrendingUp,
  ArrowRight,
  AlertTriangle,
  FileCheck2,
  Building2,
} from "lucide-react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";
import { api } from "@/services/api";
import { Badge, Button, Card, CardHeader, PageHeader } from "@/components/ui";
import { useAuth } from "@/contexts/AuthContext";

export function DashboardPage() {
  const { hasRole } = useAuth();
  const isLeadOrManager = hasRole("operations_manager", "pod_lead");
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: api.getDashboardSummary,
  });

  if (isLoading) {
    return <div className="p-8 text-sm text-slate-500">Loading operational telemetry...</div>;
  }
  if (error || !data) {
    return (
      <div className="p-6 bg-rose-50 border border-rose-200 rounded-lg text-sm text-rose-700">
        Failed to load dashboard data: {(error as Error)?.message}
      </div>
    );
  }

  const kpis = [
    { label: "Total Employees", value: data.total_employees, sub: `${data.active_employees} active`, icon: Users, color: "text-blue-600 bg-blue-50" },
    { label: "Active Brands", value: data.active_brands, sub: `${data.brands_insufficient_staffing} understaffed`, icon: Store, color: "text-indigo-600 bg-indigo-50" },
    { label: "Total Pods", value: data.total_pods, sub: `${data.total_processes} active processes`, icon: Layers, color: "text-slate-700 bg-slate-100" },
    { label: "Roster Status", value: (data.latest_roster_status || "none").replace("_", " "), sub: data.latest_roster_name || "No roster run", icon: FileCheck2, color: "text-sky-700 bg-sky-50" },
    { label: "Coverage %", value: `${data.coverage_percentage}%`, sub: `${data.employees_working_today} working today`, icon: TrendingUp, color: "text-blue-700 bg-blue-50" },
    { label: "Critical Conflicts", value: data.critical_conflicts_count, sub: `${data.unresolved_coverage_gaps} open gaps`, icon: ShieldAlert, color: data.critical_conflicts_count > 0 ? "text-rose-600 bg-rose-50" : "text-emerald-600 bg-emerald-50" },
    { label: "Pending Leaves", value: data.pending_leave_requests, sub: "Awaiting decision", icon: CalendarOff, color: "text-amber-600 bg-amber-50" },
    { label: "Unavailable Today", value: data.employees_unavailable_today, sub: `${data.employees_on_leave_today} leave • ${data.weekly_offs_today} off`, icon: UserCheck, color: "text-slate-600 bg-slate-100" },
    { label: "Understaffed Brands", value: data.brands_insufficient_staffing, sub: "Require backup or rule check", icon: Building2, color: data.brands_insufficient_staffing > 0 ? "text-rose-600 bg-rose-50" : "text-emerald-600 bg-emerald-50" },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Operations Dashboard"
        description="Live workforce coverage, critical conflict alerts, and pod utilization backed by database records."
        actions={
          <>
            {isLeadOrManager && (
              <Link to="/conflicts">
                <Button variant="secondary" size="sm">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
                  Review Conflicts ({data.critical_conflicts_count})
                </Button>
              </Link>
            )}
            <Link to="/roster">
              <Button size="sm">
                Open Monthly Roster
                <ArrowRight className="w-3.5 h-3.5" />
              </Button>
            </Link>
          </>
        }
      />

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 xl:grid-cols-9 gap-3">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <Card key={kpi.label} className="p-3.5">
              <div className="flex items-center justify-between mb-2">
                <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wide">
                  {kpi.label}
                </span>
                <div className={`w-7 h-7 rounded-md flex items-center justify-center ${kpi.color}`}>
                  <Icon className="w-3.5 h-3.5" />
                </div>
              </div>
              <div className="text-lg font-bold text-slate-900 capitalize truncate">{kpi.value}</div>
              <div className="text-[11px] text-slate-500 mt-0.5 truncate" title={kpi.sub}>
                {kpi.sub}
              </div>
            </Card>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Brand Coverage (%)"
            subtitle="Covered vs required staffing slots across active brands in latest roster"
          />
          <div className="p-4 h-72">
            {data.brand_coverage_chart.length === 0 ? (
              <div className="h-full flex items-center justify-center text-sm text-slate-400">
                Generate a monthly roster to view brand coverage metrics.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.brand_coverage_chart} margin={{ top: 8, right: 12, left: -16, bottom: 36 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis
                    dataKey="brand"
                    tick={{ fontSize: 11, fill: "#475569" }}
                    angle={-25}
                    textAnchor="end"
                    interval={0}
                    height={60}
                  />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#475569" }} />
                  <Tooltip
                    formatter={(value: any) => [`${value}%`, "Coverage"]}
                    contentStyle={{ fontSize: 12, borderRadius: 8 }}
                  />
                  <Bar dataKey="coverage" fill="#2563eb" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Pod Distribution"
            subtitle="Active employees & brands per operational pod"
          />
          <div className="p-4 h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.pod_distribution} margin={{ top: 8, right: 12, left: -16, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="pod" tick={{ fontSize: 11, fill: "#475569" }} />
                <YAxis tick={{ fontSize: 11, fill: "#475569" }} />
                <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                <Bar dataKey="employees" name="Employees" fill="#0f1b33" radius={[4, 4, 0, 0]} />
                <Bar dataKey="brands" name="Brands" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card>
          <CardHeader
            title="Upcoming Coverage Risks"
            subtitle="Unresolved blocking conflicts & gaps"
            action={
              <Link to="/conflicts" className="text-xs font-medium text-blue-600 hover:underline">
                Resolve All
              </Link>
            }
          />
          <div className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
            {data.critical_warnings.length === 0 ? (
              <div className="p-5 text-sm text-emerald-700 bg-emerald-50/50">
                No critical scheduling conflicts detected.
              </div>
            ) : (
              data.critical_warnings.map((w) => (
                <div key={w.id} className="p-3.5 text-xs space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-800">
                      {w.brand || "General"} {w.process ? `• ${w.process}` : ""}
                    </span>
                    <Badge variant={w.severity === "critical" ? "red" : "amber"}>
                      {w.severity}
                    </Badge>
                  </div>
                  <p className="text-slate-600 leading-relaxed">{w.description}</p>
                  <div className="text-[11px] text-slate-400">{w.date}</div>
                </div>
              ))
            )}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Upcoming & Pending Leaves"
            subtitle="Approved & pending requests affecting capacity"
            action={
              <Link to="/leaves" className="text-xs font-medium text-blue-600 hover:underline">
                Manage Leaves
              </Link>
            }
          />
          <div className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
            {data.upcoming_leaves.length === 0 ? (
              <div className="p-5 text-sm text-slate-400">No upcoming leaves recorded.</div>
            ) : (
              data.upcoming_leaves.map((lv) => (
                <div key={lv.id} className="p-3.5 flex items-center justify-between gap-3 text-xs">
                  <div>
                    <div className="font-semibold text-slate-800">{lv.employee_name}</div>
                    <div className="text-slate-500 mt-0.5">
                      {lv.start_date} → {lv.end_date} ({lv.leave_type.replace("_", " ")})
                    </div>
                  </div>
                  <Badge variant={lv.status === "approved" ? "green" : "amber"}>
                    {lv.status}
                  </Badge>
                </div>
              ))
            )}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Recent Roster Activity"
            subtitle="Audit log of changes, approvals, and generations"
          />
          <div className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
            {data.recent_activity.map((act) => (
              <div key={act.id} className="p-3.5 text-xs space-y-1">
                <div className="flex items-center justify-between">
                  <Badge variant="blue">{act.action}</Badge>
                  <span className="text-[11px] text-slate-400">
                    {new Date(act.created_at).toLocaleString()}
                  </span>
                </div>
                <p className="text-slate-700 font-medium">{act.summary}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
