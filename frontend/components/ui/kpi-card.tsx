import type { LucideIcon } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";

type AccentTone = "cyan" | "emerald" | "amber" | "rose" | "neutral";

const TONE_VALUE_CLASS: Record<AccentTone, string> = {
  cyan: "text-cyan-300",
  emerald: "text-emerald-300",
  amber: "text-amber-300",
  rose: "text-rose-300",
  neutral: "text-[#eef2f7]",
};

interface KpiCardProps {
  label: string;
  value: string | number;
  subtext?: string;
  tone?: AccentTone;
  icon?: LucideIcon;
  className?: string;
}

export function KpiCard({
  label,
  value,
  subtext,
  tone = "neutral",
  icon: Icon,
  className,
}: KpiCardProps) {
  return (
    <Card className={cn("transition-colors hover:border-[#2c3b54]", className)}>
      <CardContent className="p-4">
        <div className="flex items-center justify-between gap-2">
          <p className="text-[11px] font-medium uppercase tracking-wider text-[#98a6bc]">
            {label}
          </p>
          {Icon ? <Icon className="h-3.5 w-3.5 shrink-0 text-[#64748b]" aria-hidden="true" /> : null}
        </div>
        <p className={cn("mt-1.5 text-xl font-semibold tabular-nums", TONE_VALUE_CLASS[tone])}>
          {value}
        </p>
        {subtext ? (
          <p className="mt-1 text-[11px] leading-relaxed text-[#98a6bc]">{subtext}</p>
        ) : null}
      </CardContent>
    </Card>
  );
}
