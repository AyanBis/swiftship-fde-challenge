"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { FlaskConical, Lock, RefreshCw, Trash2, UploadCloud } from "lucide-react";

import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingState } from "@/components/shared/loading-state";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/select";
import { StatusBadge } from "@/components/ui/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ingestionApi } from "@/lib/api-client";
import { useOperatorMode } from "@/lib/operator-mode";
import type {
  IngestionBatchSummary,
  IngestionUploadResponse,
  RawRecordItem,
  SimulateDirtyFeedResponse,
  SimulationCleanupResponse,
  SourceSystemType,
} from "@/types/api";

export default function IngestionPage() {
  const [batches, setBatches] = useState<IngestionBatchSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [sourceSystem, setSourceSystem] = useState<SourceSystemType>("ERP_ORDERS");
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState<IngestionUploadResponse | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [selectedBatchId, setSelectedBatchId] = useState<string | null>(null);
  const [records, setRecords] = useState<RawRecordItem[]>([]);
  const [recordsLoading, setRecordsLoading] = useState(false);
  const [recordsError, setRecordsError] = useState<string | null>(null);

  const [simConfirmed, setSimConfirmed] = useState(false);
  const [simulating, setSimulating] = useState(false);
  const [simResult, setSimResult] = useState<SimulateDirtyFeedResponse | null>(null);
  const [simError, setSimError] = useState<string | null>(null);
  const [cleaning, setCleaning] = useState(false);
  const [cleanupResult, setCleanupResult] = useState<SimulationCleanupResponse | null>(null);
  const { isOperator, openUnlockModal } = useOperatorMode();

  const loadBatches = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await ingestionApi.listBatches({ limit: 50 });
      setBatches(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load batches.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBatches();
  }, [loadBatches]);

  async function handleUpload(e: FormEvent) {
    e.preventDefault();
    if (!file) {
      setUploadError("Please select a CSV or JSON file.");
      return;
    }
    if (file.size > 4 * 1024 * 1024) {
      setUploadError("File exceeds the 4 MB upload limit.");
      return;
    }
    setUploading(true);
    setUploadError(null);
    setUploadResult(null);
    try {
      const res = await ingestionApi.uploadFile(sourceSystem, file);
      setUploadResult(res);
      await loadBatches();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function inspectRecords(batchId: string) {
    setSelectedBatchId(batchId);
    setRecordsLoading(true);
    setRecordsError(null);
    try {
      const res = await ingestionApi.getBatchRecords(batchId, { limit: 50 });
      setRecords(res.items);
    } catch (err) {
      setRecordsError(err instanceof Error ? err.message : "Failed to load batch records.");
    } finally {
      setRecordsLoading(false);
    }
  }

  async function handleSimulateDirtyFeed() {
    if (!simConfirmed) {
      setSimError("Please confirm before running dirty-feed simulation.");
      return;
    }
    setSimulating(true);
    setSimError(null);
    setSimResult(null);
    setCleanupResult(null);
    try {
      const res = await ingestionApi.simulateDirtyFeed(true, true);
      setSimResult(res);
      await loadBatches();
    } catch (err) {
      setSimError(err instanceof Error ? err.message : "Simulation failed.");
    } finally {
      setSimulating(false);
    }
  }

  async function handleCleanupSimulation() {
    setCleaning(true);
    setSimError(null);
    try {
      const res = await ingestionApi.cleanupSimulation();
      setCleanupResult(res);
      setSimResult(null);
      await loadBatches();
    } catch (err) {
      setSimError(err instanceof Error ? err.message : "Cleanup failed.");
    } finally {
      setCleaning(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Source Ingestion"
        description="Idempotent CSV/JSON upload for ERP orders, carrier tracking, and billing ledgers."
        actions={
          <Button variant="secondary" size="sm" onClick={() => void loadBatches()}>
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </Button>
        }
      />

      <Card>
        <CardHeader>
          <CardTitle>Upload Source File</CardTitle>
        </CardHeader>
        <CardContent>
          {!isOperator ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#243248] bg-[#151e2e]/60 px-3.5 py-3 text-xs text-[#cbd5e1]">
              <div className="flex items-center gap-2">
                <Lock className="h-4 w-4 text-cyan-300" />
                <span>
                  <strong className="text-[#eef2f7]">Public Viewer Mode:</strong>{" "}
                  Ingestion history and raw record lineage are readable, while file uploads require Operator Authorization.
                </span>
              </div>
              <Button type="button" variant="secondary" size="sm" onClick={openUnlockModal}>
                <Lock className="h-3.5 w-3.5" />
                Unlock Operator Mode
              </Button>
            </div>
          ) : (
            <form onSubmit={(e) => void handleUpload(e)} className="flex flex-wrap items-end gap-3">
            <div>
              <label htmlFor="source-system-select" className="mb-1 block text-[11px] text-[#98a6bc]">
                Source System
              </label>
              <Select
                id="source-system-select"
                value={sourceSystem}
                onChange={(e) => setSourceSystem(e.target.value as SourceSystemType)}
              >
                <option value="ERP_ORDERS">ERP_ORDERS (CSV/JSON)</option>
                <option value="CARRIER_TRACKING">CARRIER_TRACKING (JSON)</option>
                <option value="CARRIER_BILLING">CARRIER_BILLING (CSV/JSON)</option>
              </Select>
            </div>
            <div className="flex-1 min-w-[220px]">
              <label className="mb-1 block text-[11px] text-[#98a6bc]">
                Source File (Max 4 MB / 10,000 rows)
              </label>
              <input
                type="file"
                accept=".csv,.json"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="block w-full rounded-md border border-[#2c3b54] bg-[#090d16] px-2.5 py-1.5 text-xs text-[#eef2f7]"
              />
            </div>
            <Button type="submit" variant="primary" disabled={uploading}>
              <UploadCloud className="h-3.5 w-3.5" />
              {uploading ? "Ingesting..." : "Upload & Ingest"}
            </Button>
          </form>
          )}

          {uploadError ? (
            <p className="mt-3 text-xs text-rose-400">{uploadError}</p>
          ) : null}
          {uploadResult ? (
            <div className="mt-3 rounded border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200">
              {uploadResult.message} — Valid: {uploadResult.batch.valid_records}, Duplicates:{" "}
              {uploadResult.batch.duplicate_records}, Quarantined:{" "}
              {uploadResult.batch.quarantined_records}.
            </div>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-wrap gap-2">
          <CardTitle className="flex items-center gap-2 text-xs">
            <FlaskConical className="h-4 w-4 text-cyan-300" />
            Dirty-Feed Simulation Studio
          </CardTitle>
          <Badge variant="cyan">SIM- Isolated &amp; Reversible</Badge>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          <p className="text-[#98a6bc]">
            Executes 4 synthetic <span className="font-mono text-[#eef2f7]">SIM-</span> feeds through the live ingestion &amp; reconciliation pipeline:
            (1) ERP valid + duplicate, (2) ERP schema drift with renamed column <span className="font-mono text-amber-300">carrier_name</span>,
            (3) out-of-order + duplicate + orphan tracking, and (4) billing overcharge + malformed date + unsupported currency <span className="font-mono">ZZZ</span>.
          </p>
          {!isOperator ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#243248] bg-[#151e2e]/60 px-3.5 py-2.5">
              <span className="text-[#cbd5e1]">
                Running or cleaning up live simulations requires Operator Authorization.
              </span>
              <Button type="button" variant="secondary" size="sm" onClick={openUnlockModal}>
                <Lock className="h-3.5 w-3.5" />
                Unlock Operator Mode
              </Button>
            </div>
          ) : (
            <div className="space-y-3">
              <label className="flex items-center gap-2 text-xs text-[#cbd5e1]">
                <input
                  type="checkbox"
                  checked={simConfirmed}
                  onChange={(e) => setSimConfirmed(e.target.checked)}
                  className="h-4 w-4 rounded border-[#2c3b54] bg-[#090d16]"
                />
                I confirm pushing clearly labelled <span className="font-mono">SIM-</span> synthetic dirty records through the ingestion pipeline.
              </label>
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  disabled={simulating || !simConfirmed}
                  onClick={() => void handleSimulateDirtyFeed()}
                >
                  <FlaskConical className="h-3.5 w-3.5" />
                  {simulating ? "Simulating..." : "Simulate Dirty Feed"}
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={cleaning}
                  onClick={() => void handleCleanupSimulation()}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  {cleaning ? "Cleaning..." : "Clean Up Simulation Data"}
                </Button>
              </div>
            </div>
          )}

          {simError ? (
            <div role="alert" className="rounded border border-rose-500/30 bg-rose-500/10 p-2.5 text-rose-300">
              {simError}
            </div>
          ) : null}

          {cleanupResult ? (
            <div role="status" className="rounded border border-emerald-500/30 bg-emerald-500/10 p-2.5 text-emerald-200">
              {cleanupResult.message} (Batches removed: {cleanupResult.deleted_batches}, Orders: {cleanupResult.deleted_orders}, Exceptions: {cleanupResult.deleted_exceptions})
            </div>
          ) : null}

          {simResult ? (
            <div className="space-y-2 rounded-md border border-[#1f2b3e] bg-[#151e2e]/50 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono font-semibold text-cyan-300">
                  Tag: {simResult.simulation_tag}
                </span>
                <span className="text-[#cbd5e1]">
                  New exceptions raised: <strong>{simResult.exceptions_created}</strong>
                </span>
              </div>
              <div className="space-y-1.5">
                {simResult.feeds.map((f, idx) => (
                  <div
                    key={idx}
                    className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#1f2b3e] bg-[#090d16] px-3 py-2"
                  >
                    <div>
                      <div className="font-medium text-[#eef2f7]">{f.label}</div>
                      <div className="text-[11px] text-[#98a6bc]">{f.detail}</div>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge value={f.status.startsWith("REJECTED") ? "FAILED" : f.status} label={f.status} />
                      {f.total_records > 0 ? (
                        <span className="font-mono text-[11px] text-[#98a6bc]">
                          V:{f.valid_records} D:{f.duplicate_records} Q:{f.quarantined_records}
                        </span>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {loading ? <LoadingState label="Loading batch history..." /> : null}
      {error ? <ErrorState message={error} onRetry={() => void loadBatches()} /> : null}

      {!loading && batches.length === 0 ? (
        <EmptyState
          icon={UploadCloud}
          title="No ingestion batches recorded"
          description="Upload a CSV or JSON file above to initiate an idempotent batch."
          phaseLabel="Live Ingestion"
        />
      ) : null}

      {batches.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Ingestion Batch History ({batches.length})</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#1f2b3e] bg-[#151e2e]/60 text-[#98a6bc]">
                <tr>
                  <th className="px-4 py-2.5">Source / File</th>
                  <th className="px-4 py-2.5">Format</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5 text-right">Total</th>
                  <th className="px-4 py-2.5 text-right">Valid</th>
                  <th className="px-4 py-2.5 text-right">Dup</th>
                  <th className="px-4 py-2.5 text-right">Quarantined</th>
                  <th className="px-4 py-2.5">Lineage</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1f2b3e]">
                {batches.map((b) => (
                  <tr
                    key={b.id}
                    className={`transition-colors hover:bg-[#151e2e]/40 ${
                      selectedBatchId === b.id ? "bg-cyan-500/10" : ""
                    }`}
                  >
                    <td className="px-4 py-2.5">
                      <div className="font-mono text-[#eef2f7]">{b.source_system}</div>
                      <div className="text-[11px] text-[#98a6bc]">{b.file_name}</div>
                    </td>
                    <td className="px-4 py-2.5 font-mono">{b.file_format}</td>
                    <td className="px-4 py-2.5">
                      <StatusBadge value={b.status} />
                    </td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{b.total_records}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-emerald-300">
                      {b.valid_records}
                    </td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-cyan-300">
                      {b.duplicate_records}
                    </td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-amber-300">
                      {b.quarantined_records}
                    </td>
                    <td className="px-4 py-2.5">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => void inspectRecords(b.id)}
                      >
                        Records
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      ) : null}

      {selectedBatchId ? (
        <Card>
          <CardHeader>
            <CardTitle>Raw Record Lineage ({records.length} shown)</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            {recordsLoading ? (
              <div className="p-4">
                <LoadingState label="Loading batch records..." />
              </div>
            ) : recordsError ? (
              <div className="p-4 text-xs text-rose-400">{recordsError}</div>
            ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#1f2b3e] bg-[#151e2e]/60 text-[#98a6bc]">
                <tr>
                  <th className="px-4 py-2">#</th>
                  <th className="px-4 py-2">Source ID</th>
                  <th className="px-4 py-2">Status</th>
                  <th className="px-4 py-2">Payload Hash</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1f2b3e]">
                {records.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-2 font-mono">{r.record_index}</td>
                    <td className="px-4 py-2 font-mono text-[#eef2f7]">
                      {r.source_record_id ?? "—"}
                    </td>
                    <td className="px-4 py-2">
                      <StatusBadge value={r.ingestion_status} />
                    </td>
                    <td className="px-4 py-2 font-mono text-[11px] text-[#98a6bc]">
                      {r.payload_hash.slice(0, 16)}...
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
