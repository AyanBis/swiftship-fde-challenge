"use client";

import { useMemo, useState } from "react";
import {
  CheckCircle2,
  Clock,
  FileText,
  Lock,
  Package,
  Receipt,
  ShieldAlert,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/status-badge";
import { reconciliationApi } from "@/lib/api-client";
import { useOperatorMode } from "@/lib/operator-mode";
import type { ExceptionDetailResponse, ExceptionStatus } from "@/types/api";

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

export function ExceptionDetailPanel({
  detail,
  onStatusUpdated,
}: ExceptionDetailPanelProps) {
  const [updating, setUpdating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const { isOperator, openUnlockModal } = useOperatorMode();

  const allowedNext = NEXT_STATUS_MAP[detail.status] ?? [];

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

  async function handleTransition(nextStatus: ExceptionStatus) {
    setUpdating(true);
    setError(null);
    setSuccessMsg(null);
    try {
      await reconciliationApi.updateExceptionStatus(
        detail.id,
        nextStatus,
        `Status transitioned to ${nextStatus} via Operations UI`,
      );
      setSuccessMsg(`Transitioned exception to ${nextStatus}. Audit log recorded.`);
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
            {isOperator ? (
              allowedNext.map((nextStatus) => (
                <Button
                  key={nextStatus}
                  size="sm"
                  variant={nextStatus === "RESOLVED" ? "primary" : "secondary"}
                  disabled={updating}
                  onClick={() => void handleTransition(nextStatus)}
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {nextStatus}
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
