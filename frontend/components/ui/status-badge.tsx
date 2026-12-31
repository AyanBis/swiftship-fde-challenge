import { Badge, type BadgeProps } from "@/components/ui/badge";

const VARIANT_BY_VALUE: Record<string, BadgeProps["variant"]> = {
  CRITICAL: "rose",
  HIGH: "rose",
  MEDIUM: "amber",
  LOW: "neutral",
  OPEN: "amber",
  INVESTIGATING: "cyan",
  DISPUTE_READY: "cyan",
  ESCALATED: "rose",
  RESOLVED: "emerald",
  COMPLETED: "emerald",
  COMPLETED_WITH_ERRORS: "amber",
  FAILED: "rose",
  DUPLICATE: "neutral",
  QUARANTINED: "amber",
  ACCEPTED: "emerald",
  SLA_BREACH: "amber",
  BILLING_OVERCHARGE: "cyan",
  STALLED_SHIPMENT: "rose",
  ORPHAN_OR_CONFLICT: "neutral",
};

interface StatusBadgeProps {
  value: string;
  label?: string;
  className?: string;
}

export function StatusBadge({ value, label, className }: StatusBadgeProps) {
  const variant = VARIANT_BY_VALUE[value] ?? "neutral";
  return (
    <Badge variant={variant} className={className}>
      {label ?? value}
    </Badge>
  );
}
