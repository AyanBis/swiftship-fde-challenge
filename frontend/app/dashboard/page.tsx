"use client";

import { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { Activity, Info, Lock, Play, RefreshCw } from "lucide-react";

import { ExceptionDetailPanel } from "@/components/dashboard/exception-detail-panel";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingState } from "@/components/shared/loading-state";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { StatusBadge } from "@/components/ui/status-badge";
import { diagnosticsApi, reconciliationApi } from "@/lib/api-client";
import { useOperatorMode } from "@/lib/operator-mode";

const ExposureCharts = dynamic(
  () =>
    import("@/components/dashboard/exposure-charts").then(
      (mod) => mod.ExposureCharts,
    ),
  {
    ssr: false,
    loading: () => (
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="h-[260px] animate-pulse rounded-lg border border-[#1f2b3e] bg-[#0f1623]" />
        <div className="h-[260px] animate-pulse rounded-lg border border-[#1f2b3e] bg-[#0f1623]" />
      </div>
    ),
  },
);
import type {
  ControlTowerResponse,
  ExceptionCategory,
  ExceptionDetailResponse,
  ExceptionListItem,
  ReconciliationSummaryResponse,
} from "@/types/api";

export default function DashboardPage() {
  const [summary, setSummary] = useState<ReconciliationSummaryResponse | null>(null);
  const [tower, setTower] = useState<ControlTowerResponse | null>(null);
  const [exceptions, setExceptions] = useState<ExceptionListItem[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<ExceptionDetailResponse | null>(null);

  const [carrier, setCarrier] = useState("");
  const [tier, setTier] = useState("");
  const [category, setCategory] = useState("");

  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [authNotice, setAuthNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { isOperator, openUnlockModal } = useOperatorMode();

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [s, ct] = await Promise.all([
        reconciliationApi.getSummary(),
        diagnosticsApi.getControlTower(),
      ]);
      setSummary(s);
      setTower(ct);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadExceptions = useCallback(async () => {
    try {
      const res = await reconciliationApi.listExceptions({
        carrier_code: carrier || undefined,
        customer_tier: tier || undefined,
        exception_category: (category || undefined) as ExceptionCategory | undefined,
        limit: 25,
      });
      setExceptions(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load exceptions.");
    }
  }, [carrier, tier, category]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    void loadExceptions();
  }, [loadExceptions]);

  async function handleRunReconciliation() {
    setRunning(true);
    setAuthNotice(null);
    try {
      await reconciliationApi.run();
      await Promise.all([loadDashboard(), loadExceptions()]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Reconciliation run failed.";
      if (msg.toLowerCase().includes("x-api-key") || msg.toLowerCase().includes("auth")) {
        setAuthNotice(
          "Public read-only view: mutating operations require X-API-Key authorization.",
        );
      } else {
        setError(msg);
      }
    } finally {
      setRunning(false);
    }
  }

  async function handleSelectException(id: string) {
    const detail = await reconciliationApi.getExceptionDetail(id);
    setSelectedDetail(detail);
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Operations Overview"
        description="Server-computed financial exposure, SLA compliance, and live exception investigation."
        actions={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void Promise.all([loadDashboard(), loadExceptions()])}
              disabled={loading}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
            {isOperator ? (
              <Button
                variant="primary"
                size="sm"
                onClick={() => void handleRunReconciliation()}
                disabled={running}
              >
                <Play className="h-3.5 w-3.5" />
                {running ? "Running..." : "Run Reconciliation"}
              </Button>
            ) : (
              <Button
                variant="secondary"
                size="sm"
                onClick={openUnlockModal}
                title="Reconciliation execution requires Operator Authorization"
              >
                <Lock className="h-3.5 w-3.5" />
                Read-Only (Operator Sign-In)
              </Button>
            )}
          </>
        }
      />

      <div className="flex items-start gap-2.5 rounded-md border border-cyan-500/25 bg-cyan-500/5 px-3.5 py-2.5 text-xs text-[#cbd5e1]">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-cyan-300" />
        <div>
          <span className="font-semibold text-cyan-200">Synthetic Demo Dataset &amp; Illustrative Policies: </span>
          Metrics reflect a{" "}
          <span className="font-mono">
            {summary?.observation_window?.window_days ?? "~9.8"}-day
          </span>{" "}
          sample observation window (not a full 30-day monthly loss). Identification of exposure does not imply automatic recovery.
        </div>
      </div>

      {authNotice ? (
        <div className="rounded-md border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200">
          {authNotice}
        </div>
      ) : null}

      {loading ? <LoadingState label="Loading reconciliation intelligence..." /> : null}
      {error ? <ErrorState message={error} onRetry={() => void loadDashboard()} /> : null}

      {summary ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardContent className="p-4">
                <p className="text-[11px] uppercase tracking-wider text-[#98a6bc]">
                  Cumulative Identified Exposure
                </p>
                <p className="mt-1.5 text-xl font-semibold tabular-nums text-cyan-300">
                  ${Number(summary.total_exposure_usd).toLocaleString("en-US", {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 4,
                  })}
                </p>
                <p className="mt-1 text-[11px] text-[#64748b]">
                  {summary.total_exceptions} exceptions ({summary.currency})
                  {tower
                    ? ` · Unresolved: $${tower.outstanding_unresolved_exposure_usd ?? tower.current_exposure_usd} · Resolved: $${tower.resolved_exposure_usd ?? "0.0000"}`
                    : ""}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <p className="text-[11px] uppercase tracking-wider text-[#98a6bc]">
                  SLA Breach Rate
                </p>
                <p className="mt-1.5 text-xl font-semibold tabular-nums text-[#eef2f7]">
                  {summary.sla_breach_rate_pct}%
                </p>
                <p className="mt-1 text-[11px] text-[#64748b]">
                  {summary.sla_breach_count} breaches across {summary.total_orders} orders
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <p className="text-[11px] uppercase tracking-wider text-[#98a6bc]">
                  Overcharges Found
                </p>
                <p className="mt-1.5 text-xl font-semibold tabular-nums text-emerald-300">
                  {summary.overcharges_count}
                </p>
                <p className="mt-1 text-[11px] text-[#64748b]">
                  Rate, cancelled, and duplicate bills
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <p className="text-[11px] uppercase tracking-wider text-[#98a6bc]">
                  Quarantined Records
                </p>
                <p className="mt-1.5 text-xl font-semibold tabular-nums text-amber-300">
                  {summary.quarantined_open}
                </p>
                <p className="mt-1 text-[11px] text-[#64748b]">
                  Preserved invalid/conflicting rows
                </p>
              </CardContent>
            </Card>
          </div>

          {summary.financial_distinction ? (
            <div className="grid gap-3 md:grid-cols-3">
              <Card>
                <CardContent className="flex items-center justify-between p-3.5 text-xs">
                  <span className="text-[#98a6bc]">Potential AP Recovery (Historical)</span>
                  <span className="font-mono font-semibold text-emerald-300">
                    ${summary.financial_distinction.potential_ap_recovery_usd}
                  </span>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="flex items-center justify-between p-3.5 text-xs">
                  <span className="text-[#98a6bc]">SLA Penalty Exposure (Illustrative)</span>
                  <span className="font-mono font-semibold text-cyan-300">
                    ${summary.financial_distinction.sla_penalty_exposure_usd}
                  </span>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="flex items-center justify-between p-3.5 text-xs">
                  <span className="text-[#98a6bc]">Non-Financial Operational Risks</span>
                  <span className="font-mono font-semibold text-amber-300">
                    {summary.financial_distinction.non_financial_operational_risk_count} records
                  </span>
                </CardContent>
              </Card>
            </div>
          ) : null}

          {tower ? (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-xs">
                  <Activity className="h-4 w-4 text-cyan-300" />
                  Logistics Operations Control Tower
                </CardTitle>
                <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#98a6bc]">
                  <span>Quarantine Rate: {tower.quarantine_rate_pct}%</span>
                  <span>·</span>
                  <span>Open Critical/High: {tower.open_critical_high_exceptions}</span>
                  <span>·</span>
                  <span>
                    Identified: ${tower.cumulative_identified_exposure_usd ?? summary.total_exposure_usd}
                  </span>
                  <span>·</span>
                  <span>
                    Outstanding Unresolved: ${tower.outstanding_unresolved_exposure_usd ?? tower.current_exposure_usd}
                  </span>
                  <span>·</span>
                  <span>
                    Resolved: ${tower.resolved_exposure_usd ?? "0.0000"}
                  </span>
                </div>
              </CardHeader>
              <CardContent className="grid gap-3 sm:grid-cols-3">
                {tower.feeds.map((f) => (
                  <div
                    key={f.source_system}
                    className="flex items-center justify-between rounded border border-[#1f2b3e] bg-[#151e2e]/50 px-3 py-2 text-xs"
                  >
                    <div>
                      <div className="font-mono text-[#eef2f7]">{f.source_system}</div>
                      <div className="text-[11px] text-[#64748b]">
                        {f.last_ingested_at ? f.last_ingested_at.slice(0, 19) + "Z" : "No runs"}
                      </div>
                    </div>
                    <Badge variant={f.is_stale ? "amber" : "emerald"}>
                      {f.is_stale ? "STALE" : "HEALTHY"}
                    </Badge>
                  </div>
                ))}
              </CardContent>
            </Card>
          ) : null}

          <ExposureCharts
            byCategory={summary.by_category}
            byCarrier={summary.by_carrier}
          />

          <Card>
            <CardHeader>
              <CardTitle>Top Three Corrective Actions</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto p-0">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#1f2b3e] bg-[#151e2e]/50 text-[#98a6bc]">
                  <tr>
                    <th className="px-4 py-2.5">Rank</th>
                    <th className="px-4 py-2.5">Recommended Fix</th>
                    <th className="px-4 py-2.5">Category</th>
                    <th className="px-4 py-2.5">Carriers</th>
                    <th className="px-4 py-2.5 text-right">Records</th>
                    <th className="px-4 py-2.5 text-right">Amount (USD)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1f2b3e]">
                  {summary.top_three_actions.map((act) => (
                    <tr key={act.rank} className="hover:bg-[#151e2e]/40">
                      <td className="px-4 py-2.5 font-mono text-cyan-300">#{act.rank}</td>
                      <td className="px-4 py-2.5">
                        <div className="font-medium text-[#eef2f7]">{act.recommended_fix}</div>
                        <div className="text-[11px] text-[#64748b]">{act.calculation_explanation}</div>
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge variant={act.value_type === "POTENTIAL_RECOVERY" ? "emerald" : "cyan"}>
                          {act.value_type}
                        </Badge>
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#cbd5e1]">
                        {act.carriers.join(", ")}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{act.affected_records}</td>
                      <td className="px-4 py-2.5 text-right font-mono tabular-nums font-semibold text-[#eef2f7]">
                        ${act.amount_usd}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex-wrap gap-3">
              <CardTitle>Exception Explorer (Click Any Row for Evidence)</CardTitle>
              <div className="flex flex-wrap gap-2">
                <Select
                  aria-label="Filter by carrier"
                  value={carrier}
                  onChange={(e) => setCarrier(e.target.value)}
                  className="h-8"
                >
                  <option value="">All Carriers</option>
                  <option value="DHL">DHL</option>
                  <option value="FEDEX">FEDEX</option>
                  <option value="UPS">UPS</option>
                </Select>
                <Select
                  aria-label="Filter by customer tier"
                  value={tier}
                  onChange={(e) => setTier(e.target.value)}
                  className="h-8"
                >
                  <option value="">All Tiers</option>
                  <option value="ENTERPRISE">ENTERPRISE</option>
                  <option value="STANDARD">STANDARD</option>
                </Select>
                <Select
                  aria-label="Filter by exception type"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="h-8"
                >
                  <option value="">All Exception Types</option>
                  <option value="SLA_BREACH">SLA_BREACH</option>
                  <option value="BILLING_OVERCHARGE">BILLING_OVERCHARGE</option>
                  <option value="STALLED_SHIPMENT">STALLED_SHIPMENT</option>
                  <option value="ORPHAN_OR_CONFLICT">ORPHAN_OR_CONFLICT</option>
                </Select>
              </div>
            </CardHeader>
            <CardContent className="overflow-x-auto p-0">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#1f2b3e] bg-[#151e2e]/60 text-[#98a6bc]">
                  <tr>
                    <th className="px-4 py-2">Exception</th>
                    <th className="px-4 py-2">Type</th>
                    <th className="px-4 py-2">Carrier / Tier</th>
                    <th className="px-4 py-2 text-right">Impact (USD)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1f2b3e]">
                  {exceptions.map((exc) => (
                    <tr
                      key={exc.id}
                      tabIndex={0}
                      onClick={() => void handleSelectException(exc.id)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          void handleSelectException(exc.id);
                        }
                      }}
                      className={`cursor-pointer transition-colors hover:bg-[#151e2e]/50 focus:bg-[#151e2e]/80 focus:outline-none ${
                        selectedDetail?.id === exc.id ? "bg-cyan-500/10" : ""
                      }`}
                    >
                      <td className="px-4 py-2">
                        <div className="font-mono text-[#eef2f7]">{exc.exception_key}</div>
                        <div className="max-w-lg truncate text-[11px] text-[#98a6bc]">
                          {exc.summary}
                        </div>
                      </td>
                      <td className="px-4 py-2">
                        <StatusBadge value={exc.exception_category} />
                      </td>
                      <td className="px-4 py-2 font-mono text-[#cbd5e1]">
                        {exc.carrier_code ?? "—"} / {exc.customer_tier ?? "—"}
                      </td>
                      <td className="px-4 py-2 text-right font-mono tabular-nums text-[#eef2f7]">
                        ${exc.financial_impacts[0]?.exposure_amount ?? "0.0000"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>

          {selectedDetail ? (
            <ExceptionDetailPanel
              detail={selectedDetail}
              onStatusUpdated={() => {
                void Promise.all([
                  loadDashboard(),
                  loadExceptions(),
                  handleSelectException(selectedDetail.id),
                ]);
              }}
            />
          ) : null}
        </>
      ) : null}
    </div>
  );
}
