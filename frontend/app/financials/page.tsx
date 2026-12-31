"use client";

import { useCallback, useEffect, useState } from "react";
import { Info, Landmark } from "lucide-react";

import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingState } from "@/components/shared/loading-state";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { KpiCard } from "@/components/ui/kpi-card";
import { reconciliationApi } from "@/lib/api-client";
import type { ReconciliationSummaryResponse } from "@/types/api";

export default function FinancialsPage() {
  const [summary, setSummary] = useState<ReconciliationSummaryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setSummary(await reconciliationApi.getSummary());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load financial exposure.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Financial Exposure & Ledger"
        description="Server-computed Decimal exposure separating historical disputed billing from illustrative SLA penalty risk."
      />

      {loading ? <LoadingState label="Loading financial exposure ledger..." /> : null}
      {error ? <ErrorState message={error} onRetry={() => void load()} /> : null}

      {summary && summary.total_exceptions === 0 ? (
        <EmptyState
          icon={Landmark}
          title="No financial impacts persisted yet"
          description="Run reconciliation from the Overview dashboard to compute exposure."
          phaseLabel="Financial Ledger"
        />
      ) : null}

      {summary && summary.total_exceptions > 0 ? (
        <>
          {summary.financial_distinction ? (
            <div className="grid gap-4 md:grid-cols-3">
              <KpiCard
                label="Potential AP Recovery (Historical)"
                value={`$${summary.financial_distinction.potential_ap_recovery_usd}`}
                subtext="One-time disputable billing overcharges, cancelled bills & duplicates"
                tone="emerald"
              />
              <KpiCard
                label="SLA Penalty Exposure (Illustrative)"
                value={`$${summary.financial_distinction.sla_penalty_exposure_usd}`}
                subtext="Illustrative policy penalty risk (separate from cash AP recovery)"
                tone="cyan"
              />
              <KpiCard
                label="Non-Financial Operational Risks"
                value={`${summary.financial_distinction.non_financial_operational_risk_count} records`}
                subtext="Stalled shipments & orphan/conflict anomalies requiring triage"
                tone="amber"
              />
            </div>
          ) : null}

          <div className="flex items-start gap-2.5 rounded-md border border-cyan-500/20 bg-cyan-500/5 px-3.5 py-2.5 text-xs text-[#cbd5e1]">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-cyan-300" />
            <span>
              {summary.financial_distinction?.note ??
                "Historical disputed billing is never extrapolated into monthly recurring savings."}
            </span>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Exposure by Impact Type ({summary.currency})</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {Object.entries(summary.by_impact_type).map(([k, v]) => (
                  <div
                    key={k}
                    className="flex items-center justify-between rounded border border-[#1f2b3e] bg-[#151e2e]/40 px-3 py-2"
                  >
                    <span className="font-mono text-[#eef2f7]">{k}</span>
                    <span className="font-mono tabular-nums font-semibold text-cyan-300">
                      ${v}
                    </span>
                  </div>
                ))}
                <div className="flex items-center justify-between border-t border-[#2c3b54] pt-2.5 text-sm font-semibold">
                  <span>Total Verified Exposure</span>
                  <span className="font-mono tabular-nums text-emerald-300">
                    ${summary.total_exposure_usd} USD
                  </span>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Exposure by Customer Tier</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {summary.by_customer_tier.map((t) => (
                  <div
                    key={t.customer_tier}
                    className="flex items-center justify-between rounded border border-[#1f2b3e] bg-[#151e2e]/40 px-3 py-2"
                  >
                    <div className="flex items-center gap-2">
                      <Badge variant={t.customer_tier === "ENTERPRISE" ? "cyan" : "neutral"}>
                        {t.customer_tier}
                      </Badge>
                      <span className="text-[#98a6bc]">{t.exception_count} exceptions</span>
                    </div>
                    <span className="font-mono tabular-nums font-semibold text-[#eef2f7]">
                      ${t.exposure_usd}
                    </span>
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Exposure by Carrier ({summary.currency})</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto p-0">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#1f2b3e] bg-[#151e2e]/60 text-[#98a6bc]">
                  <tr>
                    <th className="px-4 py-2.5">Carrier</th>
                    <th className="px-4 py-2.5 text-right">Exceptions</th>
                    <th className="px-4 py-2.5 text-right">Exposure (USD)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1f2b3e]">
                  {summary.by_carrier.map((c) => (
                    <tr key={c.carrier_code} className="hover:bg-[#151e2e]/40">
                      <td className="px-4 py-2.5 font-mono font-medium text-[#eef2f7]">
                        {c.carrier_code}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-[#cbd5e1]">
                        {c.exception_count}
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono tabular-nums font-semibold text-cyan-300">
                        ${c.exposure_usd}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
