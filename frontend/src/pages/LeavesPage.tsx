import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Check, X, Trash2, CalendarOff } from "lucide-react";
import { api } from "@/services/api";
import { Badge, Button, Card, CardHeader, Input, Modal, PageHeader, Select } from "@/components/ui";
import { useToast } from "@/components/ToastProvider";
import { useAuth } from "@/contexts/AuthContext";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export function LeavesPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const { user, hasRole } = useAuth();
  const isLeadOrManager = hasRole("operations_manager", "pod_lead");
  const isManager = hasRole("operations_manager");
  const isEmployeeOnly = user?.role === "employee";
  const [statusFilter, setStatusFilter] = useState("");
  const [leaveModal, setLeaveModal] = useState(false);
  const [availModal, setAvailModal] = useState(false);
  const [holidayModal, setHolidayModal] = useState(false);
  const [err, setErr] = useState("");

  const [leaveForm, setLeaveForm] = useState({
    employee_id: "",
    leave_type: "planned",
    start_date: new Date().toISOString().slice(0, 10),
    end_date: new Date().toISOString().slice(0, 10),
    reason: "",
    status: "pending",
  });

  const [availForm, setAvailForm] = useState({
    employee_id: "",
    entry_type: "weekly_off",
    day_of_week: 6,
    specific_date: new Date().toISOString().slice(0, 10),
    reason: "",
  });

  const [holidayForm, setHolidayForm] = useState({
    name: "",
    holiday_date: new Date().toISOString().slice(0, 10),
    holiday_type: "national",
    description: "",
  });

  const { data: leaves = [] } = useQuery({
    queryKey: ["leaves", statusFilter, isEmployeeOnly ? user?.employee_id : "all"],
    queryFn: () =>
      api.getLeaves({
        status: statusFilter || undefined,
        employee_id: isEmployeeOnly && user?.employee_id ? user.employee_id : undefined,
      }),
  });
  const { data: availability = [] } = useQuery({
    queryKey: ["availability"],
    queryFn: () => api.getAvailability(),
  });
  const { data: holidays = [] } = useQuery({
    queryKey: ["holidays"],
    queryFn: api.getHolidays,
  });
  const { data: employees = [] } = useQuery({
    queryKey: ["employees"],
    queryFn: () => api.getEmployees({ status: "active" }),
  });

  const leaveMut = useMutation({
    mutationFn: api.createLeave,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["leaves"] });
      qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      setLeaveModal(false);
      setErr("");
    },
    onError: (e: Error) => setErr(e.message),
  });

  const decisionMut = useMutation({
    mutationFn: ({ id, status }: { id: number; status: "approved" | "rejected" }) =>
      api.updateLeave(id, { status }),
    onSuccess: (res) => {
      toast.info(`Leave for ${res.employee_name} marked ${res.status}. Impacted rosters revalidated.`);
      qc.invalidateQueries({ queryKey: ["leaves"] });
      qc.invalidateQueries({ queryKey: ["conflicts"] });
      qc.invalidateQueries({ queryKey: ["rosters"] });
      qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      qc.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const availMut = useMutation({
    mutationFn: api.createAvailability,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["availability"] });
      setAvailModal(false);
      setErr("");
    },
    onError: (e: Error) => setErr(e.message),
  });

  const delAvailMut = useMutation({
    mutationFn: api.deleteAvailability,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["availability"] }),
  });

  const holidayMut = useMutation({
    mutationFn: api.createHoliday,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["holidays"] });
      setHolidayModal(false);
      setErr("");
    },
    onError: (e: Error) => setErr(e.message),
  });

  const delHolidayMut = useMutation({
    mutationFn: api.deleteHoliday,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["holidays"] }),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Leaves & Availability"
        description="Manage planned leaves, comp-offs, employee weekly-off patterns, and public holidays. Only approved leaves block scheduling."
        actions={
          <>
            {isLeadOrManager && (
              <Button
                variant="secondary"
                onClick={() => {
                  setErr("");
                  setAvailForm((f) => ({
                    ...f,
                    employee_id: employees[0]?.id ? String(employees[0].id) : "",
                  }));
                  setAvailModal(true);
                }}
              >
                <Plus className="w-4 h-4" />
                Configure Weekly Off / Unavailability
              </Button>
            )}
            {isManager && (
              <Button
                variant="secondary"
                onClick={() => {
                  setErr("");
                  setHolidayModal(true);
                }}
              >
                <Plus className="w-4 h-4" />
                Add Public Holiday
              </Button>
            )}
            <Button
              onClick={() => {
                setErr("");
                setLeaveForm((f) => ({
                  ...f,
                  status: "pending",
                  employee_id:
                    isEmployeeOnly && user?.employee_id
                      ? String(user.employee_id)
                      : employees[0]?.id
                        ? String(employees[0].id)
                        : "",
                }));
                setLeaveModal(true);
              }}
            >
              <Plus className="w-4 h-4" />
              Apply Leave / Comp-Off
            </Button>
          </>
        }
      />

      {/* Leaves Table */}
      <Card className="overflow-hidden">
        <CardHeader
          title="Leave Requests & Comp-Offs"
          subtitle="Approve or reject requests; approving automatically flags conflicts on generated rosters"
          action={
            <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="">All Statuses</option>
              <option value="pending">Pending</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
            </Select>
          }
        />
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold uppercase text-slate-500">
                <th className="py-3 px-4">Employee</th>
                <th className="py-3 px-4">Type</th>
                <th className="py-3 px-4">Dates</th>
                <th className="py-3 px-4">Reason</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {leaves.map((lv) => (
                <tr key={lv.id} className="hover:bg-slate-50">
                  <td className="py-3 px-4 font-medium text-slate-900">
                    {lv.employee_name}{" "}
                    <span className="text-slate-400">({lv.employee_code})</span>
                    <div className="text-[11px] text-slate-500">{lv.pod_name}</div>
                  </td>
                  <td className="py-3 px-4 capitalize">{lv.leave_type.replace("_", " ")}</td>
                  <td className="py-3 px-4">
                    {lv.start_date} → {lv.end_date}
                  </td>
                  <td className="py-3 px-4 text-slate-600 max-w-xs truncate">
                    {lv.reason || "—"}
                  </td>
                  <td className="py-3 px-4">
                    <Badge
                      variant={
                        lv.status === "approved"
                          ? "green"
                          : lv.status === "pending"
                            ? "amber"
                            : "red"
                      }
                    >
                      {lv.status}
                    </Badge>
                  </td>
                  <td className="py-3 px-4 text-right">
                    {lv.status === "pending" && isLeadOrManager ? (
                      <div className="inline-flex gap-1.5">
                        <Button
                          size="sm"
                          onClick={() => decisionMut.mutate({ id: lv.id, status: "approved" })}
                        >
                          <Check className="w-3.5 h-3.5" /> Approve
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          onClick={() => decisionMut.mutate({ id: lv.id, status: "rejected" })}
                        >
                          <X className="w-3.5 h-3.5" /> Reject
                        </Button>
                      </div>
                    ) : (
                      <span className="text-slate-400">
                        {lv.reviewed_by ? `By ${lv.reviewed_by}` : lv.status === "pending" ? "Pending review" : "Reviewed"}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Public Holidays */}
        <Card className="overflow-hidden">
          <CardHeader
            title="Public Holidays Calendar"
            subtitle="Respected by brand-process public holiday policies"
          />
          <div className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
            {holidays.map((h) => (
              <div key={h.id} className="px-4 py-3 flex items-center justify-between text-xs">
                <div>
                  <div className="font-semibold text-slate-900">{h.name}</div>
                  <div className="text-slate-500">
                    {h.holiday_date} • <span className="capitalize">{h.holiday_type}</span>
                  </div>
                </div>
                <button
                  onClick={() => delHolidayMut.mutate(h.id)}
                  className="text-slate-400 hover:text-rose-600"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </Card>

        {/* Weekly-Off Patterns & Unavailability */}
        <Card className="overflow-hidden">
          <CardHeader
            title={`Employee Weekly-Off Patterns & Unavailability (${availability.length})`}
            subtitle="Configured mandatory rest days and temporary blocks"
          />
          <div className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
            {availability.map((av) => (
              <div key={av.id} className="px-4 py-2.5 flex items-center justify-between text-xs">
                <div>
                  <div className="font-semibold text-slate-900">
                    {av.employee_name}{" "}
                    <span className="text-slate-400 font-normal">({av.employee_code})</span>
                  </div>
                  <div className="text-slate-500">
                    <Badge variant={av.entry_type === "weekly_off" ? "slate" : "amber"}>
                      {av.entry_type.replace("_", " ")}
                    </Badge>{" "}
                    {av.day_of_week !== null ? DAYS[av.day_of_week] : av.specific_date}{" "}
                    {av.reason ? `• ${av.reason}` : ""}
                  </div>
                </div>
                <button
                  onClick={() => delAvailMut.mutate(av.id)}
                  className="text-slate-400 hover:text-rose-600"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Add Leave Modal */}
      <Modal open={leaveModal} onClose={() => setLeaveModal(false)} title="Create Leave / Comp-Off">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            leaveMut.mutate({
              ...leaveForm,
              employee_id: Number(leaveForm.employee_id),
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
            value={leaveForm.employee_id}
            disabled={isEmployeeOnly}
            onChange={(e) => setLeaveForm({ ...leaveForm, employee_id: e.target.value })}
          >
            {employees.map((e) => (
              <option key={e.id} value={e.id}>
                {e.full_name} ({e.employee_code})
              </option>
            ))}
          </Select>
          <div className="grid grid-cols-2 gap-3">
            <Select
              label="Leave Type"
              value={leaveForm.leave_type}
              onChange={(e) => setLeaveForm({ ...leaveForm, leave_type: e.target.value })}
            >
              <option value="planned">Planned Leave</option>
              <option value="sick">Sick Leave</option>
              <option value="casual">Casual Leave</option>
              <option value="comp_off">Comp-Off</option>
              <option value="temporary_unavailability">Temporary Unavailability</option>
            </Select>
            {isLeadOrManager && (
              <Select
                label="Initial Status"
                value={leaveForm.status}
                onChange={(e) => setLeaveForm({ ...leaveForm, status: e.target.value })}
              >
                <option value="pending">Pending</option>
                <option value="approved">Approved</option>
              </Select>
            )}
            <Input
              label="Start Date"
              type="date"
              required
              value={leaveForm.start_date}
              onChange={(e) => setLeaveForm({ ...leaveForm, start_date: e.target.value })}
            />
            <Input
              label="End Date"
              type="date"
              required
              value={leaveForm.end_date}
              onChange={(e) => setLeaveForm({ ...leaveForm, end_date: e.target.value })}
            />
          </div>
          <Input
            label="Reason"
            value={leaveForm.reason}
            onChange={(e) => setLeaveForm({ ...leaveForm, reason: e.target.value })}
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setLeaveModal(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={leaveMut.isPending}>
              Submit Request
            </Button>
          </div>
        </form>
      </Modal>

      {/* Availability Modal */}
      <Modal
        open={availModal}
        onClose={() => setAvailModal(false)}
        title="Configure Weekly Off / Unavailability"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            availMut.mutate({
              employee_id: Number(availForm.employee_id),
              entry_type: availForm.entry_type,
              day_of_week: availForm.entry_type === "weekly_off" ? Number(availForm.day_of_week) : null,
              specific_date: availForm.entry_type !== "weekly_off" ? availForm.specific_date : null,
              is_available: false,
              reason: availForm.reason || null,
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
            value={availForm.employee_id}
            onChange={(e) => setAvailForm({ ...availForm, employee_id: e.target.value })}
          >
            {employees.map((e) => (
              <option key={e.id} value={e.id}>
                {e.full_name} ({e.employee_code})
              </option>
            ))}
          </Select>
          <Select
            label="Rule Type"
            value={availForm.entry_type}
            onChange={(e) => setAvailForm({ ...availForm, entry_type: e.target.value })}
          >
            <option value="weekly_off">Recurring Weekly Off</option>
            <option value="comp_off">Specific Comp-Off Date</option>
            <option value="temporary_unavailability">Temporary Unavailability Date</option>
          </Select>
          {availForm.entry_type === "weekly_off" ? (
            <Select
              label="Day of Week"
              value={availForm.day_of_week}
              onChange={(e) => setAvailForm({ ...availForm, day_of_week: Number(e.target.value) })}
            >
              {DAYS.map((d, idx) => (
                <option key={d} value={idx}>
                  {d}
                </option>
              ))}
            </Select>
          ) : (
            <Input
              label="Specific Date"
              type="date"
              required
              value={availForm.specific_date}
              onChange={(e) => setAvailForm({ ...availForm, specific_date: e.target.value })}
            />
          )}
          <Input
            label="Notes / Reason"
            value={availForm.reason}
            onChange={(e) => setAvailForm({ ...availForm, reason: e.target.value })}
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setAvailModal(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={availMut.isPending}>
              Save Pattern
            </Button>
          </div>
        </form>
      </Modal>

      {/* Public Holiday Modal */}
      <Modal open={holidayModal} onClose={() => setHolidayModal(false)} title="Add Public Holiday">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            holidayMut.mutate(holidayForm);
          }}
          className="space-y-4"
        >
          {err && (
            <div className="p-2.5 text-xs bg-rose-50 text-rose-700 border border-rose-200 rounded">
              {err}
            </div>
          )}
          <Input
            label="Holiday Name"
            required
            value={holidayForm.name}
            onChange={(e) => setHolidayForm({ ...holidayForm, name: e.target.value })}
          />
          <div className="grid grid-cols-2 gap-3">
            <Input
              label="Date"
              type="date"
              required
              value={holidayForm.holiday_date}
              onChange={(e) => setHolidayForm({ ...holidayForm, holiday_date: e.target.value })}
            />
            <Select
              label="Holiday Type"
              value={holidayForm.holiday_type}
              onChange={(e) => setHolidayForm({ ...holidayForm, holiday_type: e.target.value })}
            >
              <option value="national">National</option>
              <option value="regional">Regional</option>
              <option value="company">Company</option>
            </Select>
          </div>
          <Input
            label="Description"
            value={holidayForm.description}
            onChange={(e) => setHolidayForm({ ...holidayForm, description: e.target.value })}
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setHolidayModal(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={holidayMut.isPending}>
              Add Holiday
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
