"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileText,
  History,
  Lock,
  Package,
  Receipt,
  ShieldAlert,
  Sparkles,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { StatusBadge } from "@/components/ui/status-badge";
import { reconciliationApi } from "@/lib/api-client";
import { useOperatorMode } from "@/lib/operator-mode";
import type {
  AuditLogItem,
  ExceptionDetailResponse,
  ExceptionDiagnosisResponse,
  ExceptionStatus,
} from "@/types/api";

interface ExceptionDetailPanelProps {
  detail: ExceptionDetailResponse;
  onStatusUpdated?: () => void;
}

interface TimelineEntry {
  ts: string;
  source: "ERP" | "TRACKING" | "BILLING";
  label: string;
  detail: string;
  flag?: string;
}

const NEXT_STATUS_MAP: Record<string, ExceptionStatus[]> = {
  OPEN: ["INVESTIGATING", "DISPUTE_READY", "ESCALATED", "RESOLVED"],
  INVESTIGATING: ["DISPUTE_READY", "ESCALATED", "RESOLVED"],
  DISPUTE_READY: ["ESCALATED", "RESOLVED"],
  ESCALATED: ["INVESTIGATING", "RESOLVED"],
  RESOLVED: [],
};

const ACTION_META: Array<{
  status: ExceptionStatus;
  label: string;
  requiresReason: boolean;
}> = [
  { status: "INVESTIGATING", label: "Start Investigation", requiresReason: false },
  { status: "DISPUTE_READY", label: "Approve Dispute", requiresReason: false },
  { status: "ESCALATED", label: "Escalate", requiresReason: true },
  { status: "RESOLVED", label: "Mark Resolved", requiresReason: true },
];

export function ExceptionDetailPanel({
  detail,
  onStatusUpdated,
}: ExceptionDetailPanelProps) {
  const [updating, setUpdating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [pendingAction, setPendingAction] = useState<{
    status: ExceptionStatus;
    label: string;
    requiresReason: boolean;
  } | null>(null);
  const [actionReason, setActionReason] = useState("");
  const [diagnosis, setDiagnosis] = useState<ExceptionDiagnosisResponse | null>(null);
  const [diagnosing, setDiagnosing] = useState(false);
  const [diagError, setDiagError] = useState<string | null>(null);
  const [auditHistory, setAuditHistory] = useState<AuditLogItem[]>([]);
  const { isOperator, openUnlockModal } = useOperatorMode();

  const allowedNext = NEXT_STATUS_MAP[detail.status] ?? [];
  const availableActions = ACTION_META.filter((a) => allowedNext.includes(a.status));

  const loadAuditHistory = useCallback(async () => {
    try {
      const res = await reconciliationApi.listAuditLogs({
        entity_type: "reconciliation_exception",
        entity_id: detail.id,
        limit: 20,
      });
      setAuditHistory(res.items);
    } catch {
      // Non-blocking audit history fetch
    }
  }, [detail.id]);

  useEffect(() => {
    setDiagnosis(null);
    setDiagError(null);
    setPendingAction(null);
    setActionReason("");
    void loadAuditHistory();
  }, [detail.id, loadAuditHistory]);

  async function handleGenerateDiagnosis() {
    setDiagnosing(true);
    setDiagError(null);
    try {
      setDiagnosis(await reconciliationApi.diagnoseException(detail.id));
    } catch (err) {
      setDiagError(err instanceof Error ? err.message : "Failed to generate diagnosis.");
    } finally {
      setDiagnosing(false);
    }
  }

  const timeline = useMemo<TimelineEntry[]>(() => {
    const entries: TimelineEntry[] = [];
    const ord = detail.order_snapshot;
    if (ord) {
      if (ord.shipped_at) {
        entries.push({
          ts: String(ord.shipped_at),
          source: "ERP",
          label: "Order Shipped",
          detail: `Carrier ${String(ord.carrier_code ?? "—")} · Status ${String(ord.order_status ?? "—")}`,
        });
      }
      if (ord.promised_delivery_at) {
        entries.push({
          ts: String(ord.promised_delivery_at),
          source: "ERP",
          label: "Promised Delivery SLA",
          detail: `Tier ${String(ord.customer_tier ?? "—")} promised window`,
        });
      }
      if (ord.delivered_at) {
        entries.push({
          ts: String(ord.delivered_at),
          source: "ERP",
          label: "ERP Recorded Delivery",
          detail: "Canonical ERP delivery timestamp",
        });
      }
    }
    for (const evt of detail.tracking_snapshots) {
      if (evt.event_timestamp) {
        const flags: string[] = [];
        if (evt.is_late_arrival) flags.push("LATE_WEBHOOK");
        if (evt.is_out_of_order) flags.push("OUT_OF_ORDER");
        entries.push({
          ts: String(evt.event_timestamp),
          source: "TRACKING",
          label: String(evt.event_type ?? "TRACKING_EVENT"),
          detail: `Event ${String(evt.source_event_id ?? "—")}${evt.location_code ? ` @ ${String(evt.location_code)}` : ""}`,
          flag: flags.length > 0 ? flags.join(" · ") : undefined,
        });
      }
    }
    for (const inv of detail.invoice_snapshots) {
      if (inv.invoice_date) {
        entries.push({
          ts: String(inv.invoice_date),
          source: "BILLING",
          label: `Invoice ${String(inv.invoice_number ?? "—")}`,
          detail: `$${String(inv.billed_amount_usd ?? "0.0000")} USD (${String(inv.original_amount ?? "—")} ${String(inv.original_currency ?? "USD")})`,
        });
      }
    }
    return entries.sort((a, b) => a.ts.localeCompare(b.ts));
  }, [detail]);

  async function handleConfirmTransition() {
    if (!pendingAction) return;
    if (pendingAction.requiresReason && !actionReason.trim()) {
      setError(`A reason is required to ${pendingAction.label}.`);
      return;
    }
    setUpdating(true);
    setError(null);
    setSuccessMsg(null);
    try {
      await reconciliationApi.updateExceptionStatus(
        detail.id,
        pendingAction.status,
        actionReason.trim() || `${pendingAction.label} via Operations UI`,
      );
      setSuccessMsg(`Completed "${pendingAction.label}" (${pendingAction.status}). Audit log recorded.`);
      setPendingAction(null);
      setActionReason("");
      await loadAuditHistory();
      onStatusUpdated?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update status.");
    } finally {
      setUpdating(false);
    }
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex-wrap gap-3">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge value={detail.exception_category} />
              <StatusBadge value={detail.severity} />
              <StatusBadge value={detail.status} />
              {detail.carrier_code ? <Badge variant="neutral">{detail.carrier_code}</Badge> : null}
              {detail.customer_tier ? <Badge variant="neutral">{detail.customer_tier}</Badge> : null}
            </div>
            <CardTitle className="pt-0.5 font-mono text-xs text-[#cbd5e1]">
              {detail.exception_key}
            </CardTitle>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={diagnosing}
              onClick={() => void handleGenerateDiagnosis()}
            >
              <Sparkles className="h-3.5 w-3.5 text-cyan-300" />
              {diagnosing ? "Diagnosing..." : "Generate Grounded Diagnosis"}
            </Button>
            {isOperator ? (
              availableActions.map((act) => (
                <Button
                  key={act.status}
                  size="sm"
                  variant={act.status === "RESOLVED" ? "primary" : "secondary"}
                  disabled={updating}
                  onClick={() => {
                    setPendingAction(act);
                    setError(null);
                  }}
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {act.label}
                </Button>
              ))
            ) : allowedNext.length > 0 ? (
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={openUnlockModal}
                title="Lifecycle transitions require Operator Authorization"
              >
                <Lock className="h-3.5 w-3.5" />
                Read-Only (Operator Sign-In for Status Changes)
              </Button>
            ) : null}
          </div>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          {pendingAction ? (
            <div className="space-y-2.5 rounded-md border border-amber-500/30 bg-amber-500/5 p-3">
              <div className="flex items-center gap-2 font-medium text-amber-200">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                Confirm Action: {pendingAction.label} ({detail.status} → {pendingAction.status})
              </div>
              <Input
                aria-label="Action reason"
                value={actionReason}
                onChange={(e) => setActionReason(e.target.value)}
                placeholder={
                  pendingAction.requiresReason
                    ? "Enter required resolution or escalation reason..."
                    : "Optional audit note..."
                }
              />
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="primary"
                  disabled={updating}
                  onClick={() => void handleConfirmTransition()}
                >
                  {updating ? "Saving..." : `Confirm ${pendingAction.label}`}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  disabled={updating}
                  onClick={() => {
                    setPendingAction(null);
                    setActionReason("");
                  }}
                >
                  Cancel
                </Button>
              </div>
            </div>
          ) : null}
          <p className="leading-relaxed text-[#eef2f7]">
            {detail.why_raised || detail.summary}
          </p>
          {detail.recommended_action ? (
            <div className="rounded-md border border-cyan-500/25 bg-cyan-500/5 px-3.5 py-2.5 text-xs text-cyan-200">
              <span className="font-semibold">Recommended Next Action: </span>
              {detail.recommended_action}
            </div>
          ) : null}
          {successMsg ? (
            <div
              role="status"
              className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300"
            >
              {successMsg}
            </div>
          ) : null}
          {error ? (
            <div
              role="alert"
              className="rounded-md border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300"
            >
              {error}
            </div>
          ) : null}

          {detail.financial_impacts.length > 0 ? (
            <div className="rounded-md border border-[#1f2b3e] bg-[#151e2e]/60 p-3.5">
              <p className="mb-2.5 font-semibold text-cyan-300">
                Financial Impact Breakdown (USD)
              </p>
              <div className="space-y-3">
                {detail.financial_impacts.map((imp) => (
                  <div
                    key={imp.id}
                    className="grid gap-2 border-b border-[#1f2b3e] pb-2.5 text-xs text-[#98a6bc] last:border-b-0 last:pb-0 sm:grid-cols-4"
                  >
                    <div>
                      <span className="block text-[10px] uppercase tracking-wider">Type</span>
                      <span className="font-mono text-[#eef2f7]">{imp.impact_type}</span>
                    </div>
                    <div>
                      <span className="block text-[10px] uppercase tracking-wider">Expected</span>
                      <span className="font-mono tabular-nums text-[#eef2f7]">
                        ${imp.expected_amount}
                      </span>
                    </div>
                    <div>
                      <span className="block text-[10px] uppercase tracking-wider">Actual</span>
                      <span className="font-mono tabular-nums text-[#eef2f7]">
                        ${imp.actual_amount}
                      </span>
                    </div>
                    <div>
                      <span className="block text-[10px] uppercase tracking-wider">Exposure</span>
                      <span className="font-mono tabular-nums font-semibold text-emerald-300">
                        ${imp.exposure_amount}
                      </span>
                    </div>
                    <div className="text-[11px] text-[#98a6bc] sm:col-span-4">
                      {imp.calculation_notes}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {timeline.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-xs">
              <Clock className="h-4 w-4 text-cyan-300" />
              Chronological Event Timeline (UTC)
            </CardTitle>
            <span className="text-[11px] text-[#98a6bc]">
              Ordered by source event timestamp
            </span>
          </CardHeader>
          <CardContent>
            <ol className="space-y-2.5 border-l border-[#2c3b54] pl-4 text-xs">
              {timeline.map((item, i) => (
                <li key={`${item.ts}-${i}`} className="relative">
                  <span
                    className="absolute -left-[21px] top-1.5 h-2 w-2 rounded-full bg-cyan-400"
                    aria-hidden="true"
                  />
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge
                        variant={
                          item.source === "ERP"
                            ? "cyan"
                            : item.source === "BILLING"
                              ? "emerald"
                              : "neutral"
                        }
                      >
                        {item.source}
                      </Badge>
                      <span className="font-medium text-[#eef2f7]">{item.label}</span>
                      {item.flag ? <Badge variant="amber">{item.flag}</Badge> : null}
                    </div>
                    <span className="font-mono text-[11px] text-[#98a6bc]">{item.ts}</span>
                  </div>
                  <p className="mt-0.5 text-[11px] text-[#98a6bc]">{item.detail}</p>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-xs">
              <Package className="h-4 w-4 text-cyan-300" />
              ERP Order Record
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs">
            {detail.order_snapshot ? (
              <dl className="space-y-1.5">
                {Object.entries(detail.order_snapshot).map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-2 border-b border-[#1f2b3e]/50 pb-1 last:border-b-0">
                    <dt className="text-[#98a6bc]">{k}</dt>
                    <dd className="truncate font-mono text-[#eef2f7]">
                      {v === null ? "—" : String(v)}
                    </dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="text-[#64748b]">No matching ERP order (Orphan record).</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-xs">
              <FileText className="h-4 w-4 text-cyan-300" />
              Tracking Events ({detail.tracking_snapshots.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            {detail.tracking_snapshots.length > 0 ? (
              detail.tracking_snapshots.map((evt, idx) => (
                <div
                  key={String(evt.id ?? idx)}
                  className="rounded border border-[#1f2b3e] bg-[#151e2e]/50 p-2.5"
                >
                  <div className="flex justify-between gap-2 font-mono text-[#eef2f7]">
                    <span>{String(evt.event_type)}</span>
                    <span className="truncate text-[#98a6bc]">{String(evt.source_event_id)}</span>
                  </div>
                  <div className="mt-1 text-[11px] text-[#98a6bc]">
                    Event: {String(evt.event_timestamp)}
                  </div>
                </div>
              ))
            ) : (
              <p className="text-[#64748b]">No carrier tracking events recorded.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-xs">
              <Receipt className="h-4 w-4 text-cyan-300" />
              Carrier Invoices ({detail.invoice_snapshots.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            {detail.invoice_snapshots.length > 0 ? (
              detail.invoice_snapshots.map((inv, idx) => (
                <div
                  key={String(inv.id ?? idx)}
                  className="rounded border border-[#1f2b3e] bg-[#151e2e]/50 p-2.5"
                >
                  <div className="flex justify-between gap-2 font-mono text-[#eef2f7]">
                    <span>{String(inv.invoice_number)}</span>
                    <span className="tabular-nums font-semibold text-cyan-300">
                      ${String(inv.billed_amount_usd)} USD
                    </span>
                  </div>
                  <div className="mt-1 text-[11px] text-[#98a6bc]">
                    Orig: {String(inv.original_amount)} {String(inv.original_currency)} (FX{" "}
                    {String(inv.fx_rate_used)})
                  </div>
                </div>
              ))
            ) : (
              <p className="text-[#64748b]">No carrier invoices linked.</p>
            )}
          </CardContent>
        </Card>
      </div>

      {diagError ? (
        <div role="alert" className="rounded border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
          {diagError}
        </div>
      ) : null}

      {diagnosis ? (
        <Card>
          <CardHeader className="flex-wrap gap-2">
            <CardTitle className="flex items-center gap-2 text-xs">
              <Sparkles className="h-4 w-4 text-cyan-300" />
              Grounded Root-Cause Diagnosis
            </CardTitle>
            <div className="flex flex-wrap gap-2">
              <Badge variant={diagnosis.source === "llm" ? "cyan" : "emerald"}>
                {diagnosis.source === "llm" ? "LLM (Grounding Verified)" : "Deterministic Template Fallback"}
              </Badge>
              <Badge variant="neutral">Confidence: {diagnosis.confidence}</Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            <p className="text-[#eef2f7]">{diagnosis.root_cause}</p>
            <div className="grid gap-2 rounded border border-[#1f2b3e] bg-[#151e2e]/50 p-3 sm:grid-cols-3">
              <div>
                <span className="block text-[10px] uppercase text-[#98a6bc]">Expected (USD)</span>
                <span className="font-mono tabular-nums text-[#eef2f7]">
                  ${diagnosis.expected_vs_actual_usd.expected_usd ?? "0.0000"}
                </span>
              </div>
              <div>
                <span className="block text-[10px] uppercase text-[#98a6bc]">Actual (USD)</span>
                <span className="font-mono tabular-nums text-[#eef2f7]">
                  ${diagnosis.expected_vs_actual_usd.actual_usd ?? "0.0000"}
                </span>
              </div>
              <div>
                <span className="block text-[10px] uppercase text-[#98a6bc]">Authoritative Impact</span>
                <span className="font-mono tabular-nums font-semibold text-emerald-300">
                  ${diagnosis.financial_impact_usd}
                </span>
              </div>
            </div>
            <div className="text-[11px] text-[#cbd5e1]">
              <strong className="text-[#eef2f7]">Evidence Refs:</strong>{" "}
              <span className="font-mono">{diagnosis.evidence_references.join(", ") || "None"}</span>
            </div>
            {diagnosis.missing_evidence.length > 0 ? (
              <div className="text-[11px] text-amber-300">
                <strong>Missing Evidence:</strong> {diagnosis.missing_evidence.join(" · ")}
              </div>
            ) : null}
            <p className="text-[11px] text-[#98a6bc]">{diagnosis.authority_note}</p>
          </CardContent>
        </Card>
      ) : null}

      {auditHistory.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-xs">
              <History className="h-4 w-4 text-cyan-300" />
              Case Action &amp; Audit History ({auditHistory.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            {auditHistory.map((log) => (
              <div
                key={log.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#1f2b3e] bg-[#151e2e]/40 px-3 py-2"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="cyan">{log.action}</Badge>
                  <span className="font-mono text-[#eef2f7]">
                    {String(log.previous_state?.status ?? "—")} → {String(log.new_state?.status ?? "—")}
                  </span>
                  {log.metadata_json?.notes ? (
                    <span className="text-[#98a6bc]">· {String(log.metadata_json.notes)}</span>
                  ) : null}
                </div>
                <div className="font-mono text-[11px] text-[#98a6bc]">
                  {log.actor} · {log.occurred_at}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-xs">
              <ShieldAlert className="h-4 w-4 text-cyan-300" />
              Applicable Policy
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs">
            {detail.policy_snapshot ? (
              <pre className="overflow-x-auto rounded bg-[#090d16] p-3 font-mono text-[11px] text-[#cbd5e1]">
                {JSON.stringify(detail.policy_snapshot, null, 2)}
              </pre>
            ) : (
              <p className="text-[#64748b]">No carrier policy attached to this exception.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-xs">Raw Reconciliation Evidence</CardTitle>
          </CardHeader>
          <CardContent>
            <pre className="overflow-x-auto rounded bg-[#090d16] p-3 font-mono text-[11px] text-[#cbd5e1]">
              {JSON.stringify(detail.evidence_json, null, 2)}
            </pre>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
