"use client";

import { Lock, Menu, ShieldCheck } from "lucide-react";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { Badge } from "@/components/ui/badge";
import { useSystemHealth } from "@/hooks/use-system-health";
import { useOperatorMode } from "@/lib/operator-mode";

interface TopbarProps {
  onMenuClick: () => void;
}

export function Topbar({ onMenuClick }: TopbarProps) {
  const { apiHealth, dbHealth, loading, error } = useSystemHealth();
  const { isOperator, lockOperator, openUnlockModal } = useOperatorMode();

  const apiBadge = loading ? (
    <Badge variant="neutral">API: Checking</Badge>
  ) : error || !apiHealth ? (
    <Badge variant="rose">API: Offline</Badge>
  ) : (
    <Badge variant="emerald">API: Online</Badge>
  );

  const dbBadge = loading ? null : dbHealth?.database === "connected" ? (
    <Badge variant="cyan">DB: Connected</Badge>
  ) : dbHealth?.database === "unconfigured" ? (
    <Badge variant="amber">DB: Unconfigured</Badge>
  ) : (
    <Badge variant="rose">DB: Unavailable</Badge>
  );

  return (
    <header className="flex min-h-14 shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[#1f2b3e] bg-[#0b101b]/95 px-4 py-2 lg:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onMenuClick}
          className="rounded-md border border-[#1f2b3e] p-1.5 text-[#98a6bc] hover:bg-[#151e2e] hover:text-[#eef2f7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400/60 lg:hidden"
          aria-label="Open navigation"
        >
          <Menu className="h-4 w-4" />
        </button>
        <Breadcrumbs />
      </div>

      <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
        {isOperator ? (
          <button
            type="button"
            onClick={lockOperator}
            className="inline-flex items-center gap-1 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-300 hover:bg-emerald-500/20"
            title="Click to return to Public Viewer mode"
          >
            <ShieldCheck className="h-3 w-3" />
            Operator Mode
          </button>
        ) : (
          <button
            type="button"
            onClick={openUnlockModal}
            className="inline-flex items-center gap-1 rounded-md border border-[#2c3b54] bg-[#151e2e] px-2 py-0.5 text-[11px] font-medium text-[#cbd5e1] hover:border-cyan-500/40 hover:text-cyan-200"
            title="Public read-only view. Click to authorize Operator Mode."
          >
            <Lock className="h-3 w-3" />
            Public Viewer
          </button>
        )}
        {apiBadge}
        {dbBadge}
      </div>
    </header>
  );
}
