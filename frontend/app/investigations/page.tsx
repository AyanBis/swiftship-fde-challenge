"use client";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { FileSearch, Search } from "lucide-react";

import { ExceptionDetailPanel } from "@/components/dashboard/exception-detail-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingState } from "@/components/shared/loading-state";
import { PageHeader } from "@/components/shared/page-header";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { reconciliationApi } from "@/lib/api-client";
import type { ExceptionDetailResponse, ExceptionListItem } from "@/types/api";

function InvestigationsContent() {
  const searchParams = useSearchParams();
  const initialId = searchParams.get("id");

  const [exceptions, setExceptions] = useState<ExceptionListItem[]>([]);
  const [selectedId, setSelectedId] = useState<string>(initialId ?? "");
  const [caseFilter, setCaseFilter] = useState("");
  const [detail, setDetail] = useState<ExceptionDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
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
    setDetailLoading(true);
    try {
      const d = await reconciliationApi.getExceptionDetail(id);
      setDetail(d);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load exception detail.");
    } finally {
      setDetailLoading(false);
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

  const filteredCases = useMemo(() => {
    const q = caseFilter.trim().toLowerCase();
    if (!q) return exceptions;
    return exceptions.filter(
      (e) =>
        e.exception_key.toLowerCase().includes(q) ||
        e.summary.toLowerCase().includes(q) ||
        (e.carrier_code ?? "").toLowerCase().includes(q),
    );
  }, [exceptions, caseFilter]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Case Investigations"
        description="Side-by-side inspection of ERP order, carrier tracking chronology, invoice, FX normalization, and policy evidence."
        actions={
          exceptions.length > 0 ? (
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative w-48">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#64748b]" />
                <Input
                  aria-label="Filter investigation cases"
                  value={caseFilter}
                  onChange={(e) => setCaseFilter(e.target.value)}
                  placeholder="Filter case list..."
                  className="pl-8"
                />
              </div>
              <Select
                aria-label="Select exception case"
                value={selectedId}
                onChange={(e) => setSelectedId(e.target.value)}
                className="max-w-xs"
              >
                {filteredCases.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.exception_key} · {e.exception_category} ({e.status})
                  </option>
                ))}
              </Select>
            </div>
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

      {detailLoading && !detail ? <LoadingState label="Loading case evidence..." /> : null}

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
