"use client";

import { useState } from "react";
import { CheckCircle2, FileText, Lock, Package, Receipt, ShieldAlert } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { reconciliationApi } from "@/lib/api-client";
import { useOperatorMode } from "@/lib/operator-mode";
import type { ExceptionDetailResponse, ExceptionStatus } from "@/types/api";

interface ExceptionDetailPanelProps {
  detail: ExceptionDetailResponse;
  onStatusUpdated?: () => void;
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
  const { isOperator, openUnlockModal } = useOperatorMode();

  const allowedNext = NEXT_STATUS_MAP[detail.status] ?? [];

  async function handleTransition(nextStatus: ExceptionStatus) {
    setUpdating(true);
    setError(null);
    try {
      await reconciliationApi.updateExceptionStatus(
        detail.id,
        nextStatus,
        `Status transitioned to ${nextStatus} via Operations UI`,
      );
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
        <CardHeader>
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="cyan">{detail.exception_category}</Badge>
              <Badge variant={detail.severity === "CRITICAL" || detail.severity === "HIGH" ? "rose" : "amber"}>
                {detail.severity}
              </Badge>
              <Badge variant={detail.status === "RESOLVED" ? "emerald" : "neutral"}>
                {detail.status}
              </Badge>
              {detail.carrier_code ? <Badge variant="neutral">{detail.carrier_code}</Badge> : null}
              {detail.customer_tier ? <Badge variant="neutral">{detail.customer_tier}</Badge> : null}
            </div>
            <CardTitle className="pt-1 font-mono text-xs text-[#cbd5e1]">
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
          <p className="text-[#eef2f7]">{detail.why_raised || detail.summary}</p>
          {detail.recommended_action ? (
            <div className="rounded-md border border-cyan-500/20 bg-cyan-500/5 px-3 py-2 text-[11px] text-cyan-200">
              <span className="font-semibold">Recommended Next Action: </span>
              {detail.recommended_action}
            </div>
          ) : null}
          {error ? <p className="text-rose-400">{error}</p> : null}
          {detail.financial_impacts.length > 0 ? (
            <div className="rounded-md border border-[#1f2b3e] bg-[#151e2e]/60 p-3">
              <p className="mb-2 font-semibold text-cyan-300">Financial Impact Breakdown (USD)</p>
              {detail.financial_impacts.map((imp) => (
                <div
                  key={imp.id}
                  className="grid gap-2 text-xs text-[#98a6bc] sm:grid-cols-4"
                >
                  <div>
                    <span className="block text-[10px] uppercase">Type</span>
                    <span className="font-mono text-[#eef2f7]">{imp.impact_type}</span>
                  </div>
                  <div>
                    <span className="block text-[10px] uppercase">Expected</span>
                    <span className="tabular-nums font-mono text-[#eef2f7]">
                      ${imp.expected_amount}
                    </span>
                  </div>
                  <div>
                    <span className="block text-[10px] uppercase">Actual</span>
                    <span className="tabular-nums font-mono text-[#eef2f7]">
                      ${imp.actual_amount}
                    </span>
                  </div>
                  <div>
                    <span className="block text-[10px] uppercase">Exposure</span>
                    <span className="tabular-nums font-mono font-semibold text-emerald-300">
                      ${imp.exposure_amount}
                    </span>
                  </div>
                  <div className="sm:col-span-4 text-[11px] text-[#98a6bc]">
                    {imp.calculation_notes}
                  </div>
                </div>
              ))}
            </div>
          ) : null}
        </CardContent>
      </Card>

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
                  <div key={k} className="flex justify-between gap-2">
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
                  className="rounded border border-[#1f2b3e] bg-[#151e2e]/50 p-2"
                >
                  <div className="flex justify-between font-mono text-[#eef2f7]">
                    <span>{String(evt.event_type)}</span>
                    <span>{String(evt.source_event_id)}</span>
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
                  className="rounded border border-[#1f2b3e] bg-[#151e2e]/50 p-2"
                >
                  <div className="flex justify-between font-mono text-[#eef2f7]">
                    <span>{String(inv.invoice_number)}</span>
                    <span className="tabular-nums">${String(inv.billed_amount_usd)} USD</span>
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
