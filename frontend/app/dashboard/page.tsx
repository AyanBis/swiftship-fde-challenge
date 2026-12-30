"use client";

import { useCallback, useEffect, useState } from "react";
import { Play, RefreshCw } from "lucide-react";

import { ExposureCharts } from "@/components/dashboard/exposure-charts";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingState } from "@/components/shared/loading-state";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ingestionApi, reconciliationApi } from "@/lib/api-client";
import type {
  IngestionBatchSummary,
  ReconciliationRunItem,
  ReconciliationSummaryResponse,
} from "@/types/api";

export default function DashboardPage() {
  const [summary, setSummary] = useState<ReconciliationSummaryResponse | null>(null);
  const [runs, setRuns] = useState<ReconciliationRunItem[]>([]);
  const [batches, setBatches] = useState<IngestionBatchSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [s, r, b] = await Promise.all([
        reconciliationApi.getSummary(),
        reconciliationApi.listRuns(5, 0),
        ingestionApi.listBatches({ limit: 5, offset: 0 }),
      ]);
      setSummary(s);
      setRuns(r.items);
      setBatches(b.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleRunReconciliation() {
    setRunning(true);
    setError(null);
    try {
      await reconciliationApi.run();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reconciliation run failed.");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Operations Overview"
        description="Server-computed financial exposure, SLA compliance, and top corrective actions."
        actions={
          <>
            <Button variant="secondary" size="sm" onClick={() => void load()} disabled={loading}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
            <Button
              variant="primary"
              size="sm"
              onClick={() => void handleRunReconciliation()}
              disabled={running}
            >
              <Play className="h-3.5 w-3.5" />
              {running ? "Running..." : "Run Reconciliation"}
            </Button>
          </>
        }
      />

      {loading ? <LoadingState label="Loading reconciliation intelligence..." /> : null}
      {error ? <ErrorState message={error} onRetry={() => void load()} /> : null}

      {summary ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardContent className="p-4">
                <p className="text-[11px] uppercase tracking-wider text-[#98a6bc]">
                  Total Financial Exposure
                </p>
                <p className="mt-1.5 text-xl font-semibold tabular-nums text-cyan-300">
                  ${Number(summary.total_exposure_usd).toLocaleString("en-US", {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 4,
                  })}
                </p>
                <p className="mt-1 text-[11px] text-[#64748b]">
                  {summary.total_exceptions} total exceptions ({summary.currency})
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
                  Billing Overcharges Found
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
                  Open invalid or conflicting records
                </p>
              </CardContent>
            </Card>
          </div>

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
                    <th className="px-4 py-2.5">Type</th>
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

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Recent Reconciliation Runs</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {runs.length === 0 ? (
                  <p className="text-[#64748b]">No reconciliation runs recorded yet.</p>
                ) : (
                  runs.map((run) => (
                    <div
                      key={run.id}
                      className="flex items-center justify-between rounded border border-[#1f2b3e] bg-[#151e2e]/40 px-3 py-2"
                    >
                      <div>
                        <span className="font-mono text-[#eef2f7]">{run.id.slice(0, 8)}</span>
                        <span className="ml-2 text-[#98a6bc]">
                          {run.orders_evaluated} orders · +{run.exceptions_created} new
                        </span>
                      </div>
                      <Badge variant="emerald">${run.total_exposure_usd}</Badge>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Recent Ingestion Batches</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {batches.length === 0 ? (
                  <p className="text-[#64748b]">No ingestion batches recorded yet.</p>
                ) : (
                  batches.map((b) => (
                    <div
                      key={b.id}
                      className="flex items-center justify-between rounded border border-[#1f2b3e] bg-[#151e2e]/40 px-3 py-2"
                    >
                      <div>
                        <span className="font-mono text-[#eef2f7]">{b.source_system}</span>
                        <span className="ml-2 text-[#98a6bc]">
                          {b.valid_records}/{b.total_records} valid · {b.quarantined_records} quarantined
                        </span>
                      </div>
                      <Badge variant={b.status === "COMPLETED" ? "emerald" : "amber"}>
                        {b.status}
                      </Badge>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        </>
      ) : null}
    </div>
  );
}
