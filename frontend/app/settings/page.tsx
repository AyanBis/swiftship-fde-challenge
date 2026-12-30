import { Settings } from "lucide-react";

import { SystemStatusPanel } from "@/components/dashboard/system-status-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { PageHeader } from "@/components/shared/page-header";

export default function SettingsPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="System & Environment"
        description="Live backend service diagnostics, database connectivity, and operational thresholds."
      />
      <SystemStatusPanel />
      <EmptyState
        icon={Settings}
        title="Configuration managed via environment variables"
        description="Database credentials, Vercel Blob tokens, and reconciliation tolerance rules are managed server-side and never exposed to the browser."
      />
    </div>
  );
}
