"use client";

import { Database, RefreshCw, Server } from "lucide-react";

import { ErrorState } from "@/components/shared/error-state";
import { LoadingState } from "@/components/shared/loading-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useSystemHealth } from "@/hooks/use-system-health";

export function SystemStatusPanel() {
  const { apiHealth, dbHealth, loading, error, refresh } = useSystemHealth();

  if (loading) {
    return <LoadingState label="Checking FastAPI and PostgreSQL health..." />;
  }

  if (error) {
    return (
      <ErrorState
        title="Backend API unreachable"
        message={error}
        onRetry={() => void refresh()}
      />
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Platform Connectivity</CardTitle>
        <Button variant="secondary" size="sm" onClick={() => void refresh()}>
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </Button>
      </CardHeader>
      <CardContent className="grid gap-4 md:grid-cols-2">
        <div className="rounded-md border border-[#1f2b3e] bg-[#151e2e]/60 p-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-medium text-[#eef2f7]">
              <Server className="h-4 w-4 text-cyan-300" />
              <span>FastAPI Service</span>
            </div>
            <Badge variant={apiHealth?.status === "ok" ? "emerald" : "rose"}>
              {apiHealth?.status ?? "unknown"}
            </Badge>
          </div>
          <dl className="mt-3 space-y-1.5 text-xs text-[#98a6bc]">
            <div className="flex justify-between">
              <dt>Version</dt>
              <dd className="font-mono text-[#eef2f7]">
                {apiHealth?.version ?? "—"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt>Environment</dt>
              <dd className="font-mono text-[#eef2f7]">
                {apiHealth?.environment ?? "—"}
              </dd>
            </div>
          </dl>
        </div>

        <div className="rounded-md border border-[#1f2b3e] bg-[#151e2e]/60 p-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-medium text-[#eef2f7]">
              <Database className="h-4 w-4 text-cyan-300" />
              <span>Supabase PostgreSQL</span>
            </div>
            <Badge
              variant={
                dbHealth?.database === "connected"
                  ? "emerald"
                  : dbHealth?.database === "unconfigured"
                    ? "amber"
                    : "rose"
              }
            >
              {dbHealth?.database ?? "unknown"}
            </Badge>
          </div>
          <dl className="mt-3 space-y-1.5 text-xs text-[#98a6bc]">
            <div className="flex justify-between">
              <dt>Pool Mode</dt>
              <dd className="font-mono text-[#eef2f7]">
                {dbHealth?.pool_mode ?? "—"}
              </dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="shrink-0">Detail</dt>
              <dd className="truncate text-right text-[#eef2f7]">
                {dbHealth?.detail ?? "—"}
              </dd>
            </div>
          </dl>
        </div>
      </CardContent>
    </Card>
  );
}
