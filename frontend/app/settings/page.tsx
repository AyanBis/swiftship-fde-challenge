import { ShieldCheck } from "lucide-react";

import { SystemStatusPanel } from "@/components/dashboard/system-status-panel";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function SettingsPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="System & Environment"
        description="Live backend service diagnostics, database connectivity, and operational security posture."
      />
      <SystemStatusPanel />
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-xs">
            <ShieldCheck className="h-4 w-4 text-emerald-300" />
            Server-Side Security &amp; Configuration Posture
          </CardTitle>
          <Badge variant="emerald">Read-Only Safe</Badge>
        </CardHeader>
        <CardContent className="grid gap-3 text-xs sm:grid-cols-2">
          <div className="rounded border border-[#1f2b3e] bg-[#151e2e]/40 p-3">
            <p className="font-medium text-[#eef2f7]">Credential &amp; Secret Isolation</p>
            <p className="mt-1 text-[#98a6bc]">
              Database URLs, Vercel Blob tokens, and ADMIN_API_KEY are enforced server-side and never exposed to browser bundles.
            </p>
          </div>
          <div className="rounded border border-[#1f2b3e] bg-[#151e2e]/40 p-3">
            <p className="font-medium text-[#eef2f7]">Rate Limiting &amp; Mutation Guard</p>
            <p className="mt-1 text-[#98a6bc]">
              Mutating endpoints enforce X-API-Key authentication and PostgreSQL-backed sliding-window rate limiting.
            </p>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
