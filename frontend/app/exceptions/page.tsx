"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AlertOctagon, ArrowUpDown, ExternalLink, Search } from "lucide-react";

import { ExceptionDetailPanel } from "@/components/dashboard/exception-detail-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingState } from "@/components/shared/loading-state";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { reconciliationApi } from "@/lib/api-client";
import type {
  ExceptionCategory,
  ExceptionDetailResponse,
  ExceptionListItem,
  ExceptionStatus,
} from "@/types/api";

export default function ExceptionsPage() {
  const [items, setItems] = useState<ExceptionListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [carrier, setCarrier] = useState("");
  const [tier, setTier] = useState("");
  const [category, setCategory] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [sortDesc, setSortDesc] = useState(true);
  const [offset, setOffset] = useState(0);
  const pageSize = 50;

  const [selectedDetail, setSelectedDetail] = useState<ExceptionDetailResponse | null>(
    null,
  );
  const [detailLoading, setDetailLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await reconciliationApi.listExceptions({
        carrier_code: carrier || undefined,
        customer_tier: tier || undefined,
        exception_category: (category || undefined) as ExceptionCategory | undefined,
        status: (statusFilter || undefined) as ExceptionStatus | undefined,
        q: search.trim() || undefined,
        sort_by: sortDesc ? "exposure_desc" : "exposure_asc",
        limit: pageSize,
        offset,
      });
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load exceptions.");
    } finally {
      setLoading(false);
    }
  }, [carrier, tier, category, statusFilter, search, sortDesc, offset]);

  useEffect(() => {
    void load();
  }, [load]);

  async function selectException(id: string) {
    setDetailLoading(true);
    try {
      const detail = await reconciliationApi.getExceptionDetail(id);
      setSelectedDetail(detail);
    } finally {
      setDetailLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reconciliation Exceptions"
        description={`Showing ${items.length} of ${total} persisted exceptions. Click any row to inspect ERP, tracking, and invoice evidence side by side.`}
      />

      <Card>
        <CardContent className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-6">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#64748b]" />
            <input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setOffset(0);
              }}
              placeholder="Search order ID, key, or summary..."
              className="h-9 w-full rounded-md border border-[#2c3b54] bg-[#090d16] pl-8 pr-3 text-xs text-[#eef2f7] placeholder:text-[#64748b] focus:border-cyan-400 focus:outline-none"
            />
          </div>
          <select
            value={carrier}
            onChange={(e) => {
              setCarrier(e.target.value);
              setOffset(0);
            }}
            className="h-9 rounded-md border border-[#2c3b54] bg-[#090d16] px-2.5 text-xs text-[#eef2f7]"
          >
            <option value="">All Carriers</option>
            <option value="DHL">DHL</option>
            <option value="FEDEX">FEDEX</option>
            <option value="UPS">UPS</option>
          </select>
          <select
            value={tier}
            onChange={(e) => {
              setTier(e.target.value);
              setOffset(0);
            }}
            className="h-9 rounded-md border border-[#2c3b54] bg-[#090d16] px-2.5 text-xs text-[#eef2f7]"
          >
            <option value="">All Tiers</option>
            <option value="ENTERPRISE">ENTERPRISE</option>
            <option value="STANDARD">STANDARD</option>
          </select>
          <select
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setOffset(0);
            }}
            className="h-9 rounded-md border border-[#2c3b54] bg-[#090d16] px-2.5 text-xs text-[#eef2f7]"
          >
            <option value="">All Exception Types</option>
            <option value="SLA_BREACH">SLA_BREACH</option>
            <option value="BILLING_OVERCHARGE">BILLING_OVERCHARGE</option>
            <option value="STALLED_SHIPMENT">STALLED_SHIPMENT</option>
            <option value="ORPHAN_OR_CONFLICT">ORPHAN_OR_CONFLICT</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setOffset(0);
            }}
            className="h-9 rounded-md border border-[#2c3b54] bg-[#090d16] px-2.5 text-xs text-[#eef2f7]"
          >
            <option value="">All Statuses</option>
            <option value="OPEN">OPEN</option>
            <option value="INVESTIGATING">INVESTIGATING</option>
            <option value="DISPUTE_READY">DISPUTE_READY</option>
            <option value="ESCALATED">ESCALATED</option>
            <option value="RESOLVED">RESOLVED</option>
          </select>
        </CardContent>
      </Card>

      {loading ? <LoadingState label="Loading exceptions..." /> : null}
      {error ? <ErrorState message={error} onRetry={() => void load()} /> : null}

      {!loading && !error && items.length === 0 ? (
        <EmptyState
          icon={AlertOctagon}
          title="No matching exceptions"
          description="Adjust your filters or run reconciliation from the Overview dashboard."
          phaseLabel="Live Exception Queue"
        />
      ) : null}

      {!loading && items.length > 0 ? (
        <Card>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#1f2b3e] bg-[#151e2e]/60 text-[#98a6bc]">
                <tr>
                  <th className="px-4 py-2.5">Exception Key</th>
                  <th className="px-4 py-2.5">Category</th>
                  <th className="px-4 py-2.5">Carrier / Tier</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5 text-right">
                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-6 px-1 text-xs"
                      onClick={() => setSortDesc((v) => !v)}
                    >
                      Impact (USD)
                      <ArrowUpDown className="h-3 w-3" />
                    </Button>
                  </th>
                  <th className="px-4 py-2.5">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1f2b3e]">
                {items.map((exc) => {
                  const impact = exc.financial_impacts[0]?.exposure_amount ?? "0.0000";
                  const isSelected = selectedDetail?.id === exc.id;
                  return (
                    <tr
                      key={exc.id}
                      onClick={() => void selectException(exc.id)}
                      className={`cursor-pointer transition-colors hover:bg-[#151e2e]/60 ${
                        isSelected ? "bg-cyan-500/10" : ""
                      }`}
                    >
                      <td className="px-4 py-2.5">
                        <div className="font-mono text-[#eef2f7]">{exc.exception_key}</div>
                        <div className="max-w-md truncate text-[11px] text-[#98a6bc]">
                          {exc.summary}
                        </div>
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge variant="cyan">{exc.exception_category}</Badge>
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#cbd5e1]">
                        {exc.carrier_code ?? "—"} / {exc.customer_tier ?? "—"}
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge variant={exc.status === "RESOLVED" ? "emerald" : "neutral"}>
                          {exc.status}
                        </Badge>
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono tabular-nums text-[#eef2f7]">
                        ${impact}
                      </td>
                      <td className="px-4 py-2.5">
                        <Link
                          href={`/investigations?id=${exc.id}`}
                          onClick={(e) => e.stopPropagation()}
                          className="inline-flex items-center gap-1 text-cyan-300 hover:underline"
                        >
                          Open <ExternalLink className="h-3 w-3" />
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {total > pageSize ? (
              <div className="flex items-center justify-between border-t border-[#1f2b3e] px-4 py-2.5 text-xs text-[#98a6bc]">
                <span>
                  Showing {offset + 1}–{Math.min(offset + items.length, total)} of {total}
                </span>
                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={offset === 0}
                    onClick={() => setOffset((o) => Math.max(0, o - pageSize))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={offset + pageSize >= total}
                    onClick={() => setOffset((o) => o + pageSize)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      {detailLoading ? <LoadingState label="Loading side-by-side evidence..." /> : null}
      {selectedDetail ? (
        <ExceptionDetailPanel
          detail={selectedDetail}
          onStatusUpdated={() => {
            void load();
            void selectException(selectedDetail.id);
          }}
        />
      ) : null}
    </div>
  );
}
