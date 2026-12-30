"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { ROUTE_LABELS } from "@/components/layout/navigation";

export function Breadcrumbs() {
  const pathname = usePathname();
  const segments = pathname.split("/").filter(Boolean);

  return (
    <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-xs">
      <Link
        href="/dashboard"
        className="font-medium text-[#98a6bc] transition-colors hover:text-[#eef2f7]"
      >
        SWIFTSHIP
      </Link>
      {segments.map((segment, index) => {
        const href = "/" + segments.slice(0, index + 1).join("/");
        const label = ROUTE_LABELS[segment] ?? segment;
        const isLast = index === segments.length - 1;
        return (
          <span key={href} className="flex items-center gap-1.5">
            <ChevronRight className="h-3.5 w-3.5 text-[#64748b]" />
            {isLast ? (
              <span className="font-medium text-[#eef2f7]">{label}</span>
            ) : (
              <Link
                href={href}
                className="text-[#98a6bc] transition-colors hover:text-[#eef2f7]"
              >
                {label}
              </Link>
            )}
          </span>
        );
      })}
    </nav>
  );
}
