"use client";

import { useCallback, useEffect, useState } from "react";
import { ShieldCheck, X } from "lucide-react";

import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingState } from "@/components/shared/loading-state";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { StatusBadge } from "@/components/ui/status-badge";
import { diagnosticsApi, ingestionApi } from "@/lib/api-client";
import type { DataDriftResponse, QuarantineRecordItem, SourceSystemType } from "@/types/api";

export default function DataQualityPage() {
  const [items, setItems] = useState<QuarantineRecordItem[]>([]);
  const [drift, setDrift] = useState<DataDriftResponse | null>(null);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sourceFilter, setSourceFilter] = useState("");
  const [failureFilter, setFailureFilter] = useState("");
  const [selected, setSelected] = useState<QuarantineRecordItem | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [res, driftRes] = await Promise.all([
        ingestionApi.listQuarantine({
          source_system: (sourceFilter || undefined) as SourceSystemType | undefined,
          failure_code: failureFilter || undefined,
          limit: 200,
        }),
        diagnosticsApi.getDrift(),
      ]);
      setItems(res.items);
      setTotal(res.total);
      setDrift(driftRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load quarantine records.");
    } finally {
      setLoading(false);
    }
  }, [sourceFilter, failureFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Quality & Quarantine"
        description={`${total} quarantined records preserved with exact failure codes, validation stages, and original source payloads.`}
        actions={
          <div className="flex flex-wrap gap-2">
            <Select
              aria-label="Filter by source system"
              value={sourceFilter}
              onChange={(e) => setSourceFilter(e.target.value)}
            >
              <option value="">All Sources</option>
              <option value="ERP_ORDERS">ERP_ORDERS</option>
              <option value="CARRIER_TRACKING">CARRIER_TRACKING</option>
              <option value="CARRIER_BILLING">CARRIER_BILLING</option>
            </Select>
            <Select
              aria-label="Filter by failure code"
              value={failureFilter}
              onChange={(e) => setFailureFilter(e.target.value)}
            >
              <option value="">All Failure Codes</option>
              <option value="MALFORMED_DATE">MALFORMED_DATE</option>
              <option value="MISSING_IDENTIFIER">MISSING_IDENTIFIER</option>
              <option value="INVALID_AMOUNT">INVALID_AMOUNT</option>
              <option value="UNSUPPORTED_CURRENCY">UNSUPPORTED_CURRENCY</option>
              <option value="CONFLICTING_RECORD">CONFLICTING_RECORD</option>
            </Select>
          </div>
        }
      />

      {loading ? <LoadingState label="Loading quarantine records..." /> : null}
      {error ? <ErrorState message={error} onRetry={() => void load()} /> : null}

      {drift && drift.total_drift_signals > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-xs">
              Data Contract Drift Signals ({drift.total_drift_signals})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5 text-xs">
            {drift.findings.map((f, idx) => (
              <div
                key={idx}
                className="flex items-center justify-between rounded border border-[#1f2b3e] bg-[#151e2e]/40 px-3 py-2"
              >
                <span className="text-[#eef2f7]">{String(f.plain_english)}</span>
                <Badge variant="cyan">{String(f.drift_type)}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}

      {!loading && items.length === 0 ? (
        <EmptyState
          icon={ShieldCheck}
          title="No quarantined records"
          description="All ingested records passed validation or match your current filter."
          phaseLabel="Data Quality"
        />
      ) : null}

      {items.length > 0 ? (
        <Card>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#1f2b3e] bg-[#151e2e]/60 text-[#98a6bc]">
                <tr>
                  <th className="px-4 py-2.5">Source / Record ID</th>
                  <th className="px-4 py-2.5">Stage</th>
                  <th className="px-4 py-2.5">Failure Code</th>
                  <th className="px-4 py-2.5">Reason</th>
                  <th className="px-4 py-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1f2b3e]">
                {items.map((q) => (
                  <tr
                    key={q.id}
                    tabIndex={0}
                    onClick={() => setSelected(q)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        setSelected(q);
                      }
                    }}
                    className={`cursor-pointer transition-colors hover:bg-[#151e2e]/50 focus:bg-[#151e2e]/80 focus:outline-none ${
                      selected?.id === q.id ? "bg-cyan-500/10" : ""
                    }`}
                  >
                    <td className="px-4 py-2.5">
                      <div className="font-mono text-[#eef2f7]">{q.source_system}</div>
                      <div className="font-mono text-[11px] text-[#98a6bc]">
                        {q.source_record_id ?? "Missing ID"}
                      </div>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[#cbd5e1]">
                      {q.validation_stage}
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge value="QUARANTINED" label={q.failure_code} />
                    </td>
                    <td className="max-w-md truncate px-4 py-2.5 text-[#98a6bc]">
                      {q.failure_reason}
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge variant="neutral">{q.resolution_status}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      ) : null}

      {selected ? (
        <Card>
          <CardHeader>
            <CardTitle className="font-mono text-xs">
              Quarantine Record Payload — Batch {selected.batch_id}
            </CardTitle>
            <Button variant="ghost" size="sm" onClick={() => setSelected(null)} aria-label="Close payload inspector">
              <X className="h-3.5 w-3.5" />
              Close
            </Button>
          </CardHeader>
          <CardContent className="grid gap-4 lg:grid-cols-2">
            <div>
              <p className="mb-2 text-xs font-semibold text-amber-300">Validation Errors</p>
              <pre className="overflow-x-auto rounded bg-[#090d16] p-3 font-mono text-[11px] text-[#cbd5e1]">
                {JSON.stringify(selected.errors_json, null, 2)}
              </pre>
            </div>
            <div>
              <p className="mb-2 text-xs font-semibold text-cyan-300">Original Raw Payload</p>
              <pre className="overflow-x-auto rounded bg-[#090d16] p-3 font-mono text-[11px] text-[#cbd5e1]">
                {JSON.stringify(selected.raw_payload, null, 2)}
              </pre>
            </div>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
