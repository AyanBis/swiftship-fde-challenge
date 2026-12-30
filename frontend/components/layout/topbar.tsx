"use client";

import { Menu } from "lucide-react";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { Badge } from "@/components/ui/badge";
import { useSystemHealth } from "@/hooks/use-system-health";

interface TopbarProps {
  onMenuClick: () => void;
}

export function Topbar({ onMenuClick }: TopbarProps) {
  const { apiHealth, dbHealth, loading, error } = useSystemHealth();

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
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-[#1f2b3e] bg-[#0b101b]/95 px-4 lg:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onMenuClick}
          className="rounded-md border border-[#1f2b3e] p-1.5 text-[#98a6bc] hover:bg-[#151e2e] hover:text-[#eef2f7] lg:hidden"
          aria-label="Open navigation"
        >
          <Menu className="h-4 w-4" />
        </button>
        <Breadcrumbs />
      </div>

      <div className="flex items-center gap-2">
        {apiBadge}
        {dbBadge}
      </div>
    </header>
  );
}
