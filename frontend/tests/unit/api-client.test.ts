import { describe, expect, it, vi } from "vitest";

import { ApiClientError, apiFetch } from "@/lib/api-client";

describe("apiFetch", () => {
  it("returns parsed JSON payload on 200 OK", async () => {
    const mockPayload = { status: "ok", service: "SWIFTSHIP" };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(mockPayload), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
      ),
    );

    const result = await apiFetch<typeof mockPayload>("/api/health");
    expect(result).toEqual(mockPayload);
    vi.unstubAllGlobals();
  });

  it("throws ApiClientError with envelope details on error status", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: {
              code: "HTTP_404",
              message: "Not Found",
              request_id: "req-123",
            },
          }),
          {
            status: 404,
            headers: { "content-type": "application/json" },
          },
        ),
      ),
    );

    await expect(apiFetch("/api/v1/missing")).rejects.toBeInstanceOf(
      ApiClientError,
    );
    vi.unstubAllGlobals();
  });
});
