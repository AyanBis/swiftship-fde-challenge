"use client";

import { useCallback, useEffect, useState } from "react";
import { Lock, RotateCcw, ShieldCheck, X } from "lucide-react";

import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingState } from "@/components/shared/loading-state";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { StatusBadge } from "@/components/ui/status-badge";
import { diagnosticsApi, ingestionApi } from "@/lib/api-client";
import { useOperatorMode } from "@/lib/operator-mode";
import type {
  DataDriftResponse,
  QuarantineRecordItem,
  QuarantineReplayResponse,
  SourceSystemType,
} from "@/types/api";

export default function DataQualityPage() {
  const [items, setItems] = useState<QuarantineRecordItem[]>([]);
  const [drift, setDrift] = useState<DataDriftResponse | null>(null);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sourceFilter, setSourceFilter] = useState("");
  const [failureFilter, setFailureFilter] = useState("");
  const [selected, setSelected] = useState<QuarantineRecordItem | null>(null);

  const [editedFields, setEditedFields] = useState<Record<string, string>>({});
  const [replayNotes, setReplayNotes] = useState("");
  const [replayConfirmed, setReplayConfirmed] = useState(false);
  const [replaying, setReplaying] = useState(false);
  const [replayResult, setReplayResult] = useState<QuarantineReplayResponse | null>(null);
  const [replayError, setReplayError] = useState<string | null>(null);
  const { isOperator, openUnlockModal } = useOperatorMode();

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

  function selectRecord(q: QuarantineRecordItem) {
    setSelected(q);
    const flat: Record<string, string> = {};
    for (const [k, v] of Object.entries(q.raw_payload)) {
      flat[k] = v === null || v === undefined ? "" : String(v);
    }
    setEditedFields(flat);
    setReplayNotes("");
    setReplayConfirmed(false);
    setReplayResult(null);
    setReplayError(null);
  }

  async function handleReplay() {
    if (!selected) return;
    if (!replayConfirmed) {
      setReplayError("Please confirm replay before submitting.");
      return;
    }
    setReplaying(true);
    setReplayError(null);
    setReplayResult(null);
    try {
      const corrected: Record<string, unknown> = {};
      for (const [k, v] of Object.entries(editedFields)) {
        corrected[k] = v === "" ? null : v;
      }
      const res = await ingestionApi.replayQuarantine(
        selected.id,
        corrected,
        true,
        replayNotes.trim() || undefined,
      );
      setReplayResult(res);
      await load();
    } catch (err) {
      setReplayError(err instanceof Error ? err.message : "Quarantine replay failed.");
    } finally {
      setReplaying(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Quality & Quarantine"
        description={`${total} quarantined records preserved with exact failure codes, validation stages, original payloads, and operator replay.`}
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
                    onClick={() => selectRecord(q)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        selectRecord(q);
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
                      <StatusBadge
                        value={q.resolution_status === "REPROCESSED" ? "COMPLETED" : "OPEN"}
                        label={q.resolution_status}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      ) : null}

      {selected ? (
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="font-mono text-xs">
                Quarantine Record Payload &amp; Replay — Batch {selected.batch_id}
              </CardTitle>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setSelected(null)}
                aria-label="Close payload inspector"
              >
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

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-xs">
                <RotateCcw className="h-4 w-4 text-cyan-300" />
                Edit &amp; Replay Quarantined Record
              </CardTitle>
              <Badge variant={selected.resolution_status === "REPROCESSED" ? "emerald" : "amber"}>
                {selected.resolution_status}
              </Badge>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              {selected.resolution_status === "REPROCESSED" ? (
                <p className="text-emerald-300">
                  This quarantine record has already been reprocessed cleanly. Original raw payload remains preserved.
                </p>
              ) : !isOperator ? (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#243248] bg-[#151e2e]/60 px-3.5 py-3">
                  <div className="flex items-center gap-2 text-[#cbd5e1]">
                    <Lock className="h-4 w-4 text-cyan-300" />
                    <span>Editing and replaying quarantined records requires Operator Authorization.</span>
                  </div>
                  <Button type="button" size="sm" variant="secondary" onClick={openUnlockModal}>
                    <Lock className="h-3.5 w-3.5" />
                    Unlock Operator Mode
                  </Button>
                </div>
              ) : (
                <>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {Object.entries(editedFields).map(([field, val]) => (
                      <div key={field}>
                        <label
                          htmlFor={`edit-${field}`}
                          className="mb-1 block font-mono text-[11px] text-[#98a6bc]"
                        >
                          {field}
                        </label>
                        <Input
                          id={`edit-${field}`}
                          value={val}
                          onChange={(e) =>
                            setEditedFields((prev) => ({ ...prev, [field]: e.target.value }))
                          }
                        />
                      </div>
                    ))}
                  </div>
                  <div>
                    <label
                      htmlFor="replay-notes"
                      className="mb-1 block text-[11px] text-[#98a6bc]"
                    >
                      Correction Notes (recorded in Audit Log)
                    </label>
                    <Input
                      id="replay-notes"
                      value={replayNotes}
                      onChange={(e) => setReplayNotes(e.target.value)}
                      placeholder="e.g. Normalized ISO-8601 timestamp / corrected currency..."
                    />
                  </div>
                  <label className="flex items-center gap-2 text-xs text-[#cbd5e1]">
                    <input
                      type="checkbox"
                      checked={replayConfirmed}
                      onChange={(e) => setReplayConfirmed(e.target.checked)}
                      className="h-4 w-4 rounded border-[#2c3b54] bg-[#090d16]"
                    />
                    I confirm replaying this corrected record through the ingestion pipeline without overwriting existing canonical records.
                  </label>
                  <div className="flex items-center gap-3">
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      disabled={replaying || !replayConfirmed}
                      onClick={() => void handleReplay()}
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      {replaying ? "Replaying..." : "Replay Corrected Record"}
                    </Button>
                  </div>
                </>
              )}

              {replayError ? (
                <div role="alert" className="rounded border border-rose-500/30 bg-rose-500/10 p-2.5 text-rose-300">
                  {replayError}
                </div>
              ) : null}
              {replayResult ? (
                <div
                  role="status"
                  className={`rounded border p-2.5 ${
                    replayResult.replay_status === "REPROCESSED"
                      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
                      : "border-amber-500/30 bg-amber-500/10 text-amber-200"
                  }`}
                >
                  <strong>{replayResult.replay_status}:</strong> {replayResult.message} (Batch{" "}
                  <span className="font-mono">{replayResult.replay_batch_id.slice(0, 8)}</span>)
                </div>
              ) : null}
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
