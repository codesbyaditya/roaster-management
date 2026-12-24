import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Sliders, Edit2, PlusCircle } from "lucide-react";
import { api } from "@/services/api";
import type { Brand, BrandProcess, WorkingRule } from "@/types";
import { Badge, Button, Card, Input, Modal, PageHeader, Select } from "@/components/ui";
import { useAuth } from "@/contexts/AuthContext";

const DEFAULT_RULE = {
  operating_mode: "daily_except_holidays",
  works_mon: true,
  works_tue: true,
  works_wed: true,
  works_thu: true,
  works_fri: true,
  works_sat: true,
  works_sun: true,
  sunday_policy: "working",
  public_holiday_policy: "off",
  min_staffing: 1,
  max_staffing: 2,
  sunday_min_staffing: "",
  weekday_staffing_overrides: "",
  required_working_hours: 8,
  shift_window: "09:00-18:00",
};

export function BrandsPage() {
  const qc = useQueryClient();
  const { hasRole } = useAuth();
  const isManager = hasRole("operations_manager");
  const [podFilter, setPodFilter] = useState("");
  const [brandModalOpen, setBrandModalOpen] = useState(false);
  const [editingBrand, setEditingBrand] = useState<Brand | null>(null);
  const [ruleModalBp, setRuleModalBp] = useState<{ brand: Brand; bp: BrandProcess } | null>(null);
  const [addProcBrand, setAddProcBrand] = useState<Brand | null>(null);
  const [newProcId, setNewProcId] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const [brandForm, setBrandForm] = useState({
    name: "",
    code: "",
    client_name: "",
    description: "",
    pod_id: "",
    operational_status: "active",
    process_ids: [] as number[],
  });

  const [ruleForm, setRuleForm] = useState<any>({ ...DEFAULT_RULE });

  const { data: brands = [], isLoading } = useQuery({
    queryKey: ["brands", podFilter],
    queryFn: () => api.getBrands(podFilter ? Number(podFilter) : undefined),
  });
  const { data: pods = [] } = useQuery({ queryKey: ["pods"], queryFn: api.getPods });
  const { data: processes = [] } = useQuery({ queryKey: ["processes"], queryFn: api.getProcesses });

  const saveBrandMutation = useMutation({
    mutationFn: (payload: any) =>
      editingBrand ? api.updateBrand(editingBrand.id, payload) : api.createBrand(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["brands"] });
      qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      setBrandModalOpen(false);
      setEditingBrand(null);
      setErrorMsg("");
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const saveRuleMutation = useMutation({
    mutationFn: ({ bpId, payload }: { bpId: number; payload: any }) =>
      api.updateWorkingRule(bpId, payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["brands"] });
      setRuleModalBp(null);
      setErrorMsg("");
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const attachProcMutation = useMutation({
    mutationFn: ({ brandId, processId }: { brandId: number; processId: number }) =>
      api.addProcessToBrand(brandId, { process_id: processId, working_rule: DEFAULT_RULE }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["brands"] });
      setAddProcBrand(null);
      setErrorMsg("");
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const openCreateBrand = () => {
    setEditingBrand(null);
    setErrorMsg("");
    setBrandForm({
      name: "",
      code: `BRD-${String(brands.length + 1).padStart(2, "0")}`,
      client_name: "",
      description: "",
      pod_id: pods[0]?.id ? String(pods[0].id) : "",
      operational_status: "active",
      process_ids: processes.slice(0, 2).map((p) => p.id),
    });
    setBrandModalOpen(true);
  };

  const openEditBrand = (b: Brand) => {
    setEditingBrand(b);
    setErrorMsg("");
    setBrandForm({
      name: b.name,
      code: b.code,
      client_name: b.client_name,
      description: b.description || "",
      pod_id: b.pod_id ? String(b.pod_id) : "",
      operational_status: b.operational_status,
      process_ids: b.brand_processes.map((bp) => bp.process_id),
    });
    setBrandModalOpen(true);
  };

  const openRuleEditor = (brand: Brand, bp: BrandProcess) => {
    setErrorMsg("");
    setRuleModalBp({ brand, bp });
    setRuleForm(bp.working_rule ? { ...bp.working_rule } : { ...DEFAULT_RULE });
  };

  const applyModePreset = (mode: string) => {
    if (mode === "365_days") {
      setRuleForm((f: any) => ({
        ...f,
        operating_mode: mode,
        works_mon: true,
        works_tue: true,
        works_wed: true,
        works_thu: true,
        works_fri: true,
        works_sat: true,
        works_sun: true,
        sunday_policy: "working",
        public_holiday_policy: "working",
      }));
    } else if (mode === "daily_except_holidays") {
      setRuleForm((f: any) => ({
        ...f,
        operating_mode: mode,
        works_mon: true,
        works_tue: true,
        works_wed: true,
        works_thu: true,
        works_fri: true,
        works_sat: true,
        works_sun: true,
        sunday_policy: "working",
        public_holiday_policy: "off",
      }));
    } else if (mode === "mon_sat_no_holidays") {
      setRuleForm((f: any) => ({
        ...f,
        operating_mode: mode,
        works_mon: true,
        works_tue: true,
        works_wed: true,
        works_thu: true,
        works_fri: true,
        works_sat: true,
        works_sun: false,
        sunday_policy: "off",
        public_holiday_policy: "off",
      }));
    } else if (mode === "mon_fri_no_holidays") {
      setRuleForm((f: any) => ({
        ...f,
        operating_mode: mode,
        works_mon: true,
        works_tue: true,
        works_wed: true,
        works_thu: true,
        works_fri: true,
        works_sat: false,
        works_sun: false,
        sunday_policy: "off",
        public_holiday_policy: "off",
      }));
    } else {
      setRuleForm((f: any) => ({ ...f, operating_mode: mode }));
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Brands & Working Rules"
        description="Configure client accounts, per-process operating calendars, Sunday/holiday policies, and staffing thresholds."
        actions={
          <div className="flex items-center gap-2">
            <Select value={podFilter} onChange={(e) => setPodFilter(e.target.value)}>
              <option value="">All Pods</option>
              {pods.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
            {isManager && (
              <Button onClick={openCreateBrand}>
                <Plus className="w-4 h-4" />
                Add Brand
              </Button>
            )}
          </div>
        }
      />

      {isLoading ? (
        <div className="text-sm text-slate-500">Loading brands...</div>
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
          {brands.map((brand) => (
            <Card key={brand.id} className="overflow-hidden">
              <div className="px-5 py-3.5 bg-slate-50/70 border-b border-slate-200 flex items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono text-xs text-slate-500">{brand.code}</span>
                    <h3 className="font-semibold text-slate-900">{brand.name}</h3>
                    <Badge variant={brand.is_single_resource ? "slate" : "purple"}>
                      {brand.is_single_resource ? "Single-Resource" : "Multi-Resource"}
                    </Badge>
                    <Badge variant={brand.operational_status === "active" ? "green" : "amber"}>
                      {brand.operational_status}
                    </Badge>
                  </div>
                  <div className="text-xs text-slate-500 mt-0.5">
                    Client: {brand.client_name} • Pod: {brand.pod?.name || "Unassigned"} •{" "}
                    {brand.assigned_employee_count} assigned employee(s)
                  </div>
                </div>
                {isManager && (
                  <div className="flex items-center gap-1">
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        setAddProcBrand(brand);
                        const existingIds = new Set(brand.brand_processes.map((bp) => bp.process_id));
                        const avail = processes.find((p) => !existingIds.has(p.id));
                        setNewProcId(avail ? String(avail.id) : "");
                      }}
                      title="Attach Process"
                    >
                      <PlusCircle className="w-3.5 h-3.5 text-blue-600" />
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => openEditBrand(brand)}>
                      <Edit2 className="w-3.5 h-3.5" />
                    </Button>
                  </div>
                )}
              </div>

              <div className="divide-y divide-slate-100">
                {brand.brand_processes.map((bp) => {
                  const r = bp.working_rule;
                  return (
                    <div
                      key={bp.id}
                      className="px-5 py-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-xs"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <Badge variant="blue">{bp.process_code}</Badge>
                          <span className="font-semibold text-slate-800">{bp.process_name}</span>
                          {r && (
                            <span className="text-slate-500">
                              ({r.operating_mode.replaceAll("_", " ")})
                            </span>
                          )}
                        </div>
                        {r && (
                          <div className="text-[11px] text-slate-500 flex flex-wrap gap-x-3 gap-y-0.5">
                            <span>Staff: {r.min_staffing}–{r.max_staffing}</span>
                            <span>Sunday: <strong className="text-slate-700">{r.sunday_policy}</strong></span>
                            <span>Holidays: <strong className="text-slate-700">{r.public_holiday_policy}</strong></span>
                            <span>{r.required_working_hours}h ({r.shift_window})</span>
                          </div>
                        )}
                        <div className="text-[11px] text-slate-600">
                          Assigned:{" "}
                          {bp.assigned_employees.length > 0
                            ? bp.assigned_employees.map((e) => e.full_name).join(", ")
                            : "None (Coverage Risk)"}
                        </div>
                      </div>
                      {isManager && (
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => openRuleEditor(brand, bp)}
                        >
                          <Sliders className="w-3.5 h-3.5" />
                          Working Rules
                        </Button>
                      )}
                    </div>
                  );
                })}
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Create/Edit Brand Modal */}
      <Modal
        open={brandModalOpen}
        onClose={() => setBrandModalOpen(false)}
        title={editingBrand ? `Edit ${editingBrand.name}` : "Add New Brand"}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            saveBrandMutation.mutate({
              name: brandForm.name,
              code: brandForm.code,
              client_name: brandForm.client_name,
              description: brandForm.description || null,
              pod_id: brandForm.pod_id ? Number(brandForm.pod_id) : null,
              operational_status: brandForm.operational_status,
              ...(editingBrand
                ? {}
                : {
                    processes: brandForm.process_ids.map((pid) => ({
                      process_id: pid,
                      working_rule: DEFAULT_RULE,
                    })),
                  }),
            });
          }}
          className="space-y-4"
        >
          {errorMsg && (
            <div className="p-2.5 text-xs bg-rose-50 text-rose-700 border border-rose-200 rounded">
              {errorMsg}
            </div>
          )}
          <div className="grid grid-cols-2 gap-3">
            <Input
              label="Brand Name"
              required
              value={brandForm.name}
              onChange={(e) => setBrandForm({ ...brandForm, name: e.target.value })}
            />
            <Input
              label="Brand Code"
              required
              value={brandForm.code}
              onChange={(e) => setBrandForm({ ...brandForm, code: e.target.value })}
            />
            <Input
              label="Client Name"
              required
              value={brandForm.client_name}
              onChange={(e) => setBrandForm({ ...brandForm, client_name: e.target.value })}
            />
            <Select
              label="Associated Pod"
              value={brandForm.pod_id}
              onChange={(e) => setBrandForm({ ...brandForm, pod_id: e.target.value })}
            >
              <option value="">Unassigned</option>
              {pods.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </div>
          <Select
            label="Operational Status"
            value={brandForm.operational_status}
            onChange={(e) => setBrandForm({ ...brandForm, operational_status: e.target.value })}
          >
            <option value="active">Active</option>
            <option value="onboarding">Onboarding</option>
            <option value="paused">Paused</option>
            <option value="inactive">Inactive</option>
          </Select>
          <Input
            label="Description"
            value={brandForm.description}
            onChange={(e) => setBrandForm({ ...brandForm, description: e.target.value })}
          />
          {!editingBrand && (
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">
                Enabled Processes
              </label>
              <div className="flex flex-wrap gap-2">
                {processes.map((proc) => {
                  const active = brandForm.process_ids.includes(proc.id);
                  return (
                    <button
                      key={proc.id}
                      type="button"
                      onClick={() =>
                        setBrandForm((prev) => ({
                          ...prev,
                          process_ids: active
                            ? prev.process_ids.filter((id) => id !== proc.id)
                            : [...prev.process_ids, proc.id],
                        }))
                      }
                      className={`px-3 py-1.5 rounded text-xs font-medium border ${
                        active
                          ? "bg-blue-600 text-white border-blue-600"
                          : "bg-white text-slate-700 border-slate-300"
                      }`}
                    >
                      {proc.code} — {proc.name}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button type="button" variant="secondary" onClick={() => setBrandModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={saveBrandMutation.isPending}>
              {saveBrandMutation.isPending ? "Saving..." : "Save Brand"}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Attach Process Modal */}
      <Modal
        open={!!addProcBrand}
        onClose={() => setAddProcBrand(null)}
        title={`Add Process to ${addProcBrand?.name || ""}`}
      >
        <div className="space-y-4">
          <Select
            label="Process"
            value={newProcId}
            onChange={(e) => setNewProcId(e.target.value)}
          >
            <option value="">Select process...</option>
            {processes
              .filter(
                (p) => !addProcBrand?.brand_processes.some((bp) => bp.process_id === p.id)
              )
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.code} — {p.name}
                </option>
              ))}
          </Select>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setAddProcBrand(null)}>
              Cancel
            </Button>
            <Button
              disabled={!newProcId || attachProcMutation.isPending}
              onClick={() =>
                addProcBrand &&
                attachProcMutation.mutate({
                  brandId: addProcBrand.id,
                  processId: Number(newProcId),
                })
              }
            >
              Add Process
            </Button>
          </div>
        </div>
      </Modal>

      {/* Working Rule Editor Modal */}
      <Modal
        open={!!ruleModalBp}
        onClose={() => setRuleModalBp(null)}
        title={`Working Rules: ${ruleModalBp?.brand.name} — ${ruleModalBp?.bp.process_code}`}
        subtitle="Rules apply specifically to this brand-process combination"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!ruleModalBp) return;
            saveRuleMutation.mutate({
              bpId: ruleModalBp.bp.id,
              payload: {
                operating_mode: ruleForm.operating_mode,
                works_mon: !!ruleForm.works_mon,
                works_tue: !!ruleForm.works_tue,
                works_wed: !!ruleForm.works_wed,
                works_thu: !!ruleForm.works_thu,
                works_fri: !!ruleForm.works_fri,
                works_sat: !!ruleForm.works_sat,
                works_sun: !!ruleForm.works_sun,
                sunday_policy: ruleForm.sunday_policy,
                public_holiday_policy: ruleForm.public_holiday_policy,
                min_staffing: Number(ruleForm.min_staffing),
                max_staffing: Number(ruleForm.max_staffing),
                sunday_min_staffing: ruleForm.sunday_min_staffing
                  ? Number(ruleForm.sunday_min_staffing)
                  : null,
                weekday_staffing_overrides: ruleForm.weekday_staffing_overrides || null,
                required_working_hours: Number(ruleForm.required_working_hours),
                shift_window: ruleForm.shift_window,
              },
            });
          }}
          className="space-y-4"
        >
          {errorMsg && (
            <div className="p-2.5 text-xs bg-rose-50 text-rose-700 border border-rose-200 rounded">
              {errorMsg}
            </div>
          )}
          <Select
            label="Operating Calendar Preset"
            value={ruleForm.operating_mode}
            onChange={(e) => applyModePreset(e.target.value)}
          >
            <option value="365_days">365 Days (All Sundays &amp; Public Holidays Working)</option>
            <option value="daily_except_holidays">Daily Except Public Holidays</option>
            <option value="mon_sat_no_holidays">Mon–Sat (Sundays &amp; Public Holidays Off)</option>
            <option value="mon_fri_no_holidays">Mon–Fri (Weekends &amp; Holidays Off)</option>
            <option value="custom">Custom Weekday Rule</option>
          </Select>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1.5">
              Working Weekdays
            </label>
            <div className="grid grid-cols-7 gap-1.5 text-center text-xs">
              {[
                ["works_mon", "Mon"],
                ["works_tue", "Tue"],
                ["works_wed", "Wed"],
                ["works_thu", "Thu"],
                ["works_fri", "Fri"],
                ["works_sat", "Sat"],
                ["works_sun", "Sun"],
              ].map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() =>
                    setRuleForm((f: any) => ({
                      ...f,
                      operating_mode: "custom",
                      [key]: !f[key],
                    }))
                  }
                  className={`py-2 rounded border font-medium ${
                    ruleForm[key]
                      ? "bg-blue-600 text-white border-blue-600"
                      : "bg-slate-50 text-slate-500 border-slate-200"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <Select
              label="Sunday Policy"
              value={ruleForm.sunday_policy}
              onChange={(e) => setRuleForm({ ...ruleForm, sunday_policy: e.target.value })}
            >
              <option value="working">Working</option>
              <option value="off">Off</option>
              <option value="reduced">Reduced</option>
            </Select>
            <Select
              label="Public Holiday Policy"
              value={ruleForm.public_holiday_policy}
              onChange={(e) =>
                setRuleForm({ ...ruleForm, public_holiday_policy: e.target.value })
              }
            >
              <option value="working">Working</option>
              <option value="off">Off</option>
              <option value="optional">Optional</option>
            </Select>
            <Input
              label="Min Staffing"
              type="number"
              min={1}
              max={20}
              value={ruleForm.min_staffing}
              onChange={(e) => setRuleForm({ ...ruleForm, min_staffing: Number(e.target.value) })}
            />
            <Input
              label="Max Staffing"
              type="number"
              min={1}
              max={20}
              value={ruleForm.max_staffing}
              onChange={(e) => setRuleForm({ ...ruleForm, max_staffing: Number(e.target.value) })}
            />
            <Input
              label="Required Hours / Day"
              type="number"
              step="0.5"
              min={1}
              max={24}
              value={ruleForm.required_working_hours}
              onChange={(e) =>
                setRuleForm({ ...ruleForm, required_working_hours: Number(e.target.value) })
              }
            />
            <Input
              label="Shift Window"
              value={ruleForm.shift_window}
              onChange={(e) => setRuleForm({ ...ruleForm, shift_window: e.target.value })}
            />
            {ruleForm.sunday_policy === "reduced" && (
              <Input
                label="Sunday Reduced Min Staff"
                type="number"
                min={1}
                max={20}
                value={ruleForm.sunday_min_staffing || ""}
                onChange={(e) =>
                  setRuleForm({ ...ruleForm, sunday_min_staffing: e.target.value })
                }
              />
            )}
            <Input
              label="Day Staffing JSON (0=Mon..6=Sun)"
              placeholder='e.g. {"0":2,"6":1}'
              value={ruleForm.weekday_staffing_overrides || ""}
              onChange={(e) =>
                setRuleForm({ ...ruleForm, weekday_staffing_overrides: e.target.value })
              }
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button type="button" variant="secondary" onClick={() => setRuleModalBp(null)}>
              Cancel
            </Button>
            <Button type="submit" disabled={saveRuleMutation.isPending}>
              {saveRuleMutation.isPending ? "Saving..." : "Save Working Rules"}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
