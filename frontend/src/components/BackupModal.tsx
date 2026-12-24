import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, AlertTriangle, ShieldCheck, UserPlus, Sparkles } from "lucide-react";
import { api } from "@/services/api";
import type { BackupCandidate } from "@/types";
import { Badge, Button, Input, Modal } from "@/components/ui";
import { useToast } from "@/components/ToastProvider";

export function BackupModal({
  open,
  onClose,
  rosterId,
  targetDate,
  brandName,
  processCode,
  brandProcessId,
  conflictId,
  replaceAssignmentId,
}: {
  open: boolean;
  onClose: () => void;
  rosterId: number | null;
  targetDate: string;
  brandName: string;
  processCode: string;
  brandProcessId: number | null;
  conflictId?: number | null;
  replaceAssignmentId?: number | null;
}) {
  const qc = useQueryClient();
  const toast = useToast();
  const [selectedEmpId, setSelectedEmpId] = useState<number | null>(null);
  const [reason, setReason] = useState("Covering coverage gap via backup recommendation");

  const { data: candidates = [], isLoading } = useQuery({
    queryKey: ["backup-candidates", rosterId, targetDate, brandProcessId],
    queryFn: () => api.getBackupRecommendations(rosterId!, targetDate, brandProcessId!),
    enabled: open && !!rosterId && !!targetDate && !!brandProcessId,
  });

  useEffect(() => {
    if (candidates.length > 0 && !selectedEmpId) {
      const best = candidates.find((c) => c.is_available && !c.would_cause_conflict) || candidates[0];
      setSelectedEmpId(best.employee_id);
    }
  }, [candidates, selectedEmpId]);

  useEffect(() => {
    if (!open) setSelectedEmpId(null);
  }, [open]);

  const applyMut = useMutation({
    mutationFn: () =>
      api.applyBackup(rosterId!, {
        conflict_id: conflictId ?? null,
        assignment_date: targetDate,
        brand_process_id: brandProcessId!,
        employee_id: selectedEmpId!,
        replace_assignment_id: replaceAssignmentId ?? null,
        reason,
      }),
    onSuccess: (updated) => {
      toast.success(
        `Backup applied & roster revalidated (${updated.coverage_percentage}% coverage, ${updated.gap_count} gaps).`
      );
      qc.invalidateQueries({ queryKey: ["roster-detail", rosterId] });
      qc.invalidateQueries({ queryKey: ["rosters"] });
      qc.invalidateQueries({ queryKey: ["conflicts"] });
      qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      qc.invalidateQueries({ queryKey: ["notifications"] });
      onClose();
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const chosen: BackupCandidate | undefined = candidates.find((c) => c.employee_id === selectedEmpId);

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Backup Recommendations — ${brandName} (${processCode})`}
      subtitle={`Date: ${targetDate} • Select a candidate to review impact before confirming`}
      maxWidth="max-w-2xl"
    >
      <div className="space-y-4">
        {isLoading ? (
          <div className="py-8 text-center text-sm text-slate-500">
            Ranking eligible backup employees across pods...
          </div>
        ) : candidates.length === 0 ? (
          <div className="p-4 bg-rose-50 border border-rose-200 rounded-md text-xs text-rose-800">
            No active employees are eligible for {processCode}. Grant eligibility under Employees first.
          </div>
        ) : (
          <>
            <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
              {candidates.map((cand, idx) => {
                const isSelected = cand.employee_id === selectedEmpId;
                return (
                  <button
                    key={cand.employee_id}
                    type="button"
                    onClick={() => setSelectedEmpId(cand.employee_id)}
                    className={`w-full text-left p-3 rounded-lg border transition-colors ${
                      isSelected
                        ? "border-blue-600 bg-blue-50/70 ring-1 ring-blue-500"
                        : "border-slate-200 bg-white hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-[11px] font-bold px-1.5 py-0.5 rounded bg-slate-100 text-slate-700">
                          #{idx + 1}
                        </span>
                        <span className="font-semibold text-sm text-slate-900">
                          {cand.employee_name}
                        </span>
                        <span className="text-xs text-slate-500">({cand.employee_code})</span>
                        {cand.same_pod && <Badge variant="purple">Same Pod</Badge>}
                        {cand.already_assigned_to_brand && (
                          <Badge variant="blue">Brand Familiar</Badge>
                        )}
                      </div>
                      <div className="flex items-center gap-1.5">
                        {cand.is_available && !cand.would_cause_conflict ? (
                          <Badge variant="green">Recommended (Score {cand.score})</Badge>
                        ) : cand.is_available ? (
                          <Badge variant="amber">Conflict Risk</Badge>
                        ) : (
                          <Badge variant="red">Unavailable</Badge>
                        )}
                      </div>
                    </div>
                    <div className="mt-1.5 text-xs text-slate-600 flex flex-wrap gap-x-2">
                      {cand.reasons.map((r, i) => (
                        <span key={i}>• {r}</span>
                      ))}
                    </div>
                    <div
                      className={`mt-1.5 text-[11px] font-medium ${
                        cand.would_cause_conflict ? "text-amber-700" : "text-emerald-700"
                      }`}
                    >
                      {cand.impact_summary}
                    </div>
                  </button>
                );
              })}
            </div>

            {chosen && (
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-2">
                <div className="flex items-center gap-1.5 font-semibold text-slate-800">
                  {chosen.would_cause_conflict ? (
                    <AlertTriangle className="w-4 h-4 text-amber-600" />
                  ) : (
                    <ShieldCheck className="w-4 h-4 text-emerald-600" />
                  )}
                  Impact Preview for {chosen.employee_name}
                </div>
                <p className="text-slate-600">{chosen.impact_summary}</p>
                <p className="text-slate-500">
                  Current workload: {chosen.monthly_working_days} days this month •{" "}
                  {chosen.weekly_working_days}/{chosen.max_weekly_days} days in target week.
                </p>
              </div>
            )}

            <Input
              label="Audit Reason / Manager Note"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <Button type="button" variant="secondary" onClick={onClose}>
                Cancel
              </Button>
              <Button
                type="button"
                disabled={!selectedEmpId || !chosen?.is_available || applyMut.isPending}
                onClick={() => applyMut.mutate()}
              >
                <UserPlus className="w-4 h-4" />
                {applyMut.isPending ? "Applying & Revalidating..." : "Confirm & Apply Backup"}
              </Button>
            </div>
          </>
        )}
      </div>
    </Modal>
  );
}
