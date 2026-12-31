"use client";

import { useState, type ReactNode } from "react";

import { Sidebar } from "@/components/layout/sidebar";
import { Topbar } from "@/components/layout/topbar";
import { OperatorProvider } from "@/lib/operator-mode";

export function AppShell({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <OperatorProvider>
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:border focus:border-cyan-400 focus:bg-[#0f1623] focus:px-3 focus:py-2 focus:text-xs focus:font-medium focus:text-cyan-200"
      >
        Skip to main content
      </a>
      <div className="flex min-h-screen bg-[#090d16] text-[#eef2f7]">
        <Sidebar
          mobileOpen={mobileOpen}
          onClose={() => setMobileOpen(false)}
        />
        <div className="flex min-w-0 flex-1 flex-col">
          <Topbar onMenuClick={() => setMobileOpen(true)} />
          <main id="main-content" className="flex-1 px-4 py-6 lg:px-8">
            {children}
          </main>
        </div>
      </div>
    </OperatorProvider>
  );
}
