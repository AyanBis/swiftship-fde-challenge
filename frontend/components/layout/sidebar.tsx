"use client";

import { PackageCheck, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { NAV_ITEMS } from "@/components/layout/navigation";
import { cn } from "@/lib/utils";

interface SidebarProps {
  mobileOpen: boolean;
  onClose: () => void;
}

export function Sidebar({ mobileOpen, onClose }: SidebarProps) {
  const pathname = usePathname();

  const sections: Array<{ key: "operations" | "governance"; title: string }> = [
    { key: "operations", title: "Operations" },
    { key: "governance", title: "Finance & Governance" },
  ];

  const navContent = (
    <div className="flex h-full flex-col border-r border-[#1f2b3e] bg-[#0b101b]">
      <div className="flex h-14 items-center justify-between border-b border-[#1f2b3e] px-4">
        <Link
          href="/dashboard"
          className="flex items-center gap-2.5 text-[#eef2f7]"
          onClick={onClose}
        >
          <div className="flex h-7 w-7 items-center justify-center rounded-md border border-cyan-500/40 bg-cyan-500/15 text-cyan-300">
            <PackageCheck className="h-4 w-4" />
          </div>
          <div className="leading-none">
            <span className="block text-sm font-semibold tracking-wide">
              SWIFTSHIP
            </span>
            <span className="mt-0.5 block text-[10px] uppercase tracking-widest text-[#64748b]">
              Ops Intelligence
            </span>
          </div>
        </Link>
        <button
          type="button"
          onClick={onClose}
          className="rounded-md p-1 text-[#98a6bc] hover:bg-[#151e2e] lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
        {sections.map((section) => (
          <div key={section.key}>
            <p className="mb-2 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-[#64748b]">
              {section.title}
            </p>
            <ul className="space-y-1">
              {NAV_ITEMS.filter((item) => item.section === section.key).map(
                (item) => {
                  const Icon = item.icon;
                  const active =
                    pathname === item.href ||
                    pathname.startsWith(`${item.href}/`);
                  return (
                    <li key={item.href}>
                      <Link
                        href={item.href}
                        onClick={onClose}
                        className={cn(
                          "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-xs font-medium transition-colors",
                          active
                            ? "border border-cyan-500/30 bg-cyan-500/10 text-cyan-200"
                            : "border border-transparent text-[#98a6bc] hover:bg-[#151e2e] hover:text-[#eef2f7]",
                        )}
                      >
                        <Icon
                          className={cn(
                            "h-4 w-4 shrink-0",
                            active ? "text-cyan-300" : "text-[#64748b]",
                          )}
                        />
                        <span>{item.label}</span>
                      </Link>
                    </li>
                  );
                },
              )}
            </ul>
          </div>
        ))}
      </div>

      <div className="border-t border-[#1f2b3e] px-4 py-3 text-[11px] text-[#64748b]">
        <div className="flex items-center justify-between">
          <span>Platform</span>
          <span className="font-mono text-[#98a6bc]">Phase 0</span>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden w-60 shrink-0 lg:block">{navContent}</aside>
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/60"
            onClick={onClose}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 max-w-[80vw]">{navContent}</aside>
        </div>
      ) : null}
    </>
  );
}
