import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  phaseLabel?: string;
  action?: ReactNode;
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  phaseLabel = "Phase 0 — Awaiting Live Data",
  action,
}: EmptyStateProps) {
  return (
    <Card className="border-dashed border-[#2c3b54] bg-[#0f1623]/70">
      <CardContent className="flex flex-col items-center justify-center px-6 py-12 text-center">
        <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg border border-[#2c3b54] bg-[#151e2e] text-cyan-300">
          <Icon className="h-5 w-5" />
        </div>
        <Badge variant="neutral" className="mb-2.5">
          {phaseLabel}
        </Badge>
        <h3 className="text-sm font-semibold text-[#eef2f7]">{title}</h3>
        <p className="mt-1.5 max-w-md text-xs leading-relaxed text-[#98a6bc]">
          {description}
        </p>
        {action ? <div className="mt-4">{action}</div> : null}
      </CardContent>
    </Card>
  );
}
