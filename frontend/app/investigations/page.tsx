"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { FileSearch } from "lucide-react";

import { ExceptionDetailPanel } from "@/components/dashboard/exception-detail-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingState } from "@/components/shared/loading-state";
import { PageHeader } from "@/components/shared/page-header";
import { reconciliationApi } from "@/lib/api-client";
import type { ExceptionDetailResponse, ExceptionListItem } from "@/types/api";

function InvestigationsContent() {
  const searchParams = useSearchParams();
  const initialId = searchParams.get("id");

  const [exceptions, setExceptions] = useState<ExceptionListItem[]>([]);
  const [selectedId, setSelectedId] = useState<string>(initialId ?? "");
  const [detail, setDetail] = useState<ExceptionDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadList = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await reconciliationApi.listExceptions({ limit: 100 });
      setExceptions(res.items);
      if (!selectedId && res.items[0]) {
        setSelectedId(res.items[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load exceptions.");
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  const loadDetail = useCallback(async (id: string) => {
    if (!id) return;
    try {
      const d = await reconciliationApi.getExceptionDetail(id);
      setDetail(d);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load exception detail.");
    }
  }, []);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  useEffect(() => {
    if (selectedId) {
      void loadDetail(selectedId);
    }
  }, [selectedId, loadDetail]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Case Investigations"
        description="Side-by-side inspection of ERP order, carrier tracking, invoice, FX normalization, and policy evidence."
        actions={
          exceptions.length > 0 ? (
            <select
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
              className="h-9 max-w-xs rounded-md border border-[#2c3b54] bg-[#090d16] px-2.5 text-xs text-[#eef2f7]"
            >
              {exceptions.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.exception_key} ({e.status})
                </option>
              ))}
            </select>
          ) : null
        }
      />

      {loading ? <LoadingState label="Loading investigation cases..." /> : null}
      {error ? <ErrorState message={error} onRetry={() => void loadList()} /> : null}

      {!loading && !error && exceptions.length === 0 ? (
        <EmptyState
          icon={FileSearch}
          title="No exceptions available to investigate"
          description="Run reconciliation from the Operations Overview to generate cases."
          phaseLabel="Live Investigation"
        />
      ) : null}

      {detail ? (
        <ExceptionDetailPanel
          detail={detail}
          onStatusUpdated={() => {
            void loadList();
            void loadDetail(detail.id);
          }}
        />
      ) : null}
    </div>
  );
}

export default function InvestigationsPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading investigation workspace..." />}>
      <InvestigationsContent />
    </Suspense>
  );
}
