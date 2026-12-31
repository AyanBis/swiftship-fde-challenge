"use client";

import { useCallback, useEffect, useState } from "react";
import { History, RefreshCw } from "lucide-react";

import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingState } from "@/components/shared/loading-state";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { KpiCard } from "@/components/ui/kpi-card";
import { StatusBadge } from "@/components/ui/status-badge";
import { ingestionApi, reconciliationApi } from "@/lib/api-client";
import type {
  AuditLogItem,
  IngestionBatchSummary,
  ReconciliationRunItem,
} from "@/types/api";

export default function AuditPage() {
  const [runs, setRuns] = useState<ReconciliationRunItem[]>([]);
  const [batches, setBatches] = useState<IngestionBatchSummary[]>([]);
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [r, b, l] = await Promise.all([
        reconciliationApi.listRuns(20, 0),
        ingestionApi.listBatches({ limit: 20, offset: 0 }),
        reconciliationApi.listAuditLogs({ limit: 50, offset: 0 }),
      ]);
      setRuns(r.items);
      setBatches(b.items);
      setLogs(l.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load audit trail.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function isOperatorActor(actor: string): boolean {
    return actor.startsWith("operator");
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Immutable Audit Trail"
        description="Reconciliation run history, ingestion batches, and state-transition audit log entries."
        actions={
          <Button variant="secondary" size="sm" onClick={() => void load()}>
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </Button>
        }
      />

      {loading ? <LoadingState label="Loading audit trail..." /> : null}
      {error ? <ErrorState message={error} onRetry={() => void load()} /> : null}

      {!loading && runs.length === 0 && batches.length === 0 && logs.length === 0 ? (
        <EmptyState
          icon={History}
          title="No audit events recorded"
          description="Ingestion runs, reconciliation executions, and exception transitions will appear here."
          phaseLabel="Audit Log"
        />
      ) : null}

      {!loading && (runs.length > 0 || batches.length > 0 || logs.length > 0) ? (
        <div className="grid gap-4 sm:grid-cols-3">
          <KpiCard
            label="Reconciliation Runs"
            value={runs.length}
            subtext={runs[0] ? `Latest: ${runs[0].status}` : "No runs"}
            tone="cyan"
          />
          <KpiCard
            label="Ingestion Batches"
            value={batches.length}
            subtext={batches[0] ? `Latest: ${batches[0].source_system}` : "No batches"}
            tone="emerald"
          />
          <KpiCard
            label="Audit Log Entries"
            value={logs.length}
            subtext="Append-only system & operator events"
            tone="neutral"
          />
        </div>
      ) : null}

      {logs.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Audit Log Entries ({logs.length})</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#1f2b3e] bg-[#151e2e]/60 text-[#98a6bc]">
                <tr>
                  <th className="px-4 py-2.5">Action</th>
                  <th className="px-4 py-2.5">Entity</th>
                  <th className="px-4 py-2.5">Actor</th>
                  <th className="px-4 py-2.5">Timestamp (UTC)</th>
                  <th className="px-4 py-2.5">State Change</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1f2b3e]">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-[#151e2e]/40">
                    <td className="px-4 py-2.5">
                      <Badge variant="cyan">{log.action}</Badge>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[#eef2f7]">
                      {log.entity_type} · {log.entity_id.slice(0, 8)}
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge variant={isOperatorActor(log.actor) ? "emerald" : "neutral"}>
                        {isOperatorActor(log.actor) ? "Operator" : "System"} · {log.actor}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[#98a6bc]">
                      {log.occurred_at}
                    </td>
                    <td className="max-w-sm truncate px-4 py-2.5 font-mono text-[11px] text-[#cbd5e1]">
                      {log.new_state
                        ? Object.entries(log.new_state)
                            .map(([k, v]) => `${k}=${String(v)}`)
                            .join(" · ")
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      ) : null}

      {runs.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Recent Reconciliation Runs ({runs.length})</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#1f2b3e] bg-[#151e2e]/60 text-[#98a6bc]">
                <tr>
                  <th className="px-4 py-2.5">Run ID</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5 text-right">Orders</th>
                  <th className="px-4 py-2.5 text-right">Exceptions</th>
                  <th className="px-4 py-2.5 text-right">Exposure (USD)</th>
                  <th className="px-4 py-2.5">Started</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1f2b3e]">
                {runs.map((r) => (
                  <tr key={r.id} className="hover:bg-[#151e2e]/40">
                    <td className="px-4 py-2.5 font-mono text-[#eef2f7]">
                      {r.id.slice(0, 8)}
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge value={r.status} />
                    </td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{r.orders_evaluated}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{r.exceptions_created}</td>
                    <td className="px-4 py-2.5 text-right font-mono tabular-nums text-cyan-300">
                      ${r.total_exposure_usd}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[#98a6bc]">{r.started_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
