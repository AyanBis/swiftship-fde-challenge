import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ExceptionDetailPanel } from "@/components/dashboard/exception-detail-panel";
import { apiFetch } from "@/lib/api-client";
import { OperatorProvider, useOperatorMode } from "@/lib/operator-mode";
import type { ExceptionDetailResponse } from "@/types/api";

const SAMPLE_DETAIL: ExceptionDetailResponse = {
  id: "exc-1",
  exception_key: "SLA_BREACH:ORD-1001",
  exception_category: "SLA_BREACH",
  exception_code: "DELIVERED_LATE",
  severity: "HIGH",
  status: "OPEN",
  carrier_code: "CARRIER_A",
  customer_tier: "ENTERPRISE",
  order_id: "ord-1",
  invoice_id: null,
  tracking_event_id: null,
  summary: "Delivered after promised delivery timestamp.",
  evidence_json: {},
  detected_at: "2026-12-10T00:00:00Z",
  resolved_at: null,
  financial_impacts: [],
  order_snapshot: null,
  invoice_snapshots: [],
  tracking_snapshots: [],
  policy_snapshot: null,
  why_raised: "Delivered 6 hours after SLA.",
  recommended_action: "File SLA penalty credit claim.",
};

describe("Public Viewer vs Operator Mode", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    window.sessionStorage.clear();
    document.body.innerHTML = "";
  });

  it("renders read-only control instead of status mutation buttons in public viewer mode", async () => {
    const container = document.createElement("div");
    document.body.appendChild(container);
    const root = createRoot(container);

    await act(async () => {
      root.render(
        <OperatorProvider>
          <ExceptionDetailPanel detail={SAMPLE_DETAIL} />
        </OperatorProvider>,
      );
    });

    expect(container.textContent).toContain("Read-Only (Operator Sign-In for Status Changes)");
    expect(container.textContent).not.toContain("INVESTIGATING");
    expect(container.textContent).not.toContain("RESOLVED");
    root.unmount();
  });

  it("rejects invalid operator key without elevating mode and attaches valid key on apiFetch", async () => {
    const fetchMock = vi.fn().mockImplementation((_url: string, init?: RequestInit) => {
      const headers = (init?.headers ?? {}) as Record<string, string>;
      if (headers["X-API-Key"] === "valid-op-key") {
        return Promise.resolve(
          new Response(
            JSON.stringify({ mode: "operator", authenticated: true, mutations_configured: true }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({ mode: "public_viewer", authenticated: false, mutations_configured: true }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    const capturedRef: { current: ReturnType<typeof useOperatorMode> | null } = {
      current: null,
    };
    function Probe() {
      const ctx = useOperatorMode();
      capturedRef.current = ctx;
      return <div data-mode={ctx.mode}>{ctx.mode}</div>;
    }

    const container = document.createElement("div");
    document.body.appendChild(container);
    const root = createRoot(container);

    await act(async () => {
      root.render(
        <OperatorProvider>
          <Probe />
        </OperatorProvider>,
      );
    });

    expect(capturedRef.current?.mode).toBe("public_viewer");

    let unlocked = true;
    await act(async () => {
      unlocked = await capturedRef.current!.unlockOperator("wrong-key");
    });
    expect(unlocked).toBe(false);
    expect(capturedRef.current?.mode).toBe("public_viewer");
    expect(window.sessionStorage.getItem("swiftship_operator_key")).toBeNull();

    await act(async () => {
      unlocked = await capturedRef.current!.unlockOperator("valid-op-key");
    });
    expect(unlocked).toBe(true);
    expect(capturedRef.current?.mode).toBe("operator");

    await apiFetch("/api/v1/reconciliation/summary");
    const lastCallHeaders = fetchMock.mock.calls.at(-1)?.[1]?.headers as Record<string, string>;
    expect(lastCallHeaders["X-API-Key"]).toBe("valid-op-key");

    root.unmount();
  });
});
