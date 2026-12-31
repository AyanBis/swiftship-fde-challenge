import { expect, test } from "@playwright/test";

test.describe("SWIFTSHIP End-to-End Operational Journeys", () => {
  test("1. Dashboard overview -> filter & inspect exception side-by-side", async ({
    page,
  }) => {
    const pageErrors: string[] = [];
    page.on("pageerror", (e) => pageErrors.push(e.message));

    await page.goto("/dashboard");
    await expect(page.getByText("Cumulative Identified Exposure")).toBeVisible();
    await expect(page.getByText(/Outstanding Unresolved:/)).toBeVisible();
    await expect(page.getByText(/Resolved: \$/).first()).toBeVisible();
    await expect(page.getByText("Logistics Operations Control Tower")).toBeVisible();

    await page.getByLabel("Filter by carrier").selectOption("DHL");
    const firstRow = page.locator("table").last().locator("tbody tr").first();
    await expect(firstRow).toBeVisible();
    await firstRow.click();

    await expect(page.getByText("ERP Order Record")).toBeVisible();
    await expect(page.getByRole("heading", { name: /Tracking Events/ })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Carrier Invoices/ })).toBeVisible();
    expect(pageErrors).toEqual([]);
  });

  test("2. Ingestion -> batch table & raw record lineage", async ({ page }) => {
    await page.goto("/ingestion");
    await expect(page.getByText("Ingestion Batch History")).toBeVisible();
    await page.getByRole("button", { name: "Records" }).first().click();
    await expect(page.getByRole("heading", { name: /Raw Record Lineage/ })).toBeVisible();
  });

  test("3. Financials -> exposure breakdown by impact type & tier", async ({
    page,
  }) => {
    await page.goto("/financials");
    await expect(page.getByText("Total Verified Exposure")).toBeVisible();
    await expect(page.getByText("Exposure by Customer Tier")).toBeVisible();
  });

  test("4. Data Quality -> quarantine table & drift signals", async ({ page }) => {
    await page.goto("/data-quality");
    await expect(page.getByText("Data Contract Drift Signals")).toBeVisible();
    const firstRow = page.locator("tbody tr").first();
    await firstRow.click();
    await expect(page.getByText("Original Raw Payload")).toBeVisible();
  });

  test("5. Audit trail & Settings health check", async ({ page }) => {
    await page.goto("/audit");
    await expect(page.getByRole("heading", { name: /Audit Log Entries/ })).toBeVisible();

    await page.goto("/settings");
    await expect(page.getByText("Platform Connectivity")).toBeVisible();
    await expect(page.getByText("connected", { exact: true })).toBeVisible();
  });

  test("6. Public Viewer read-only behavior & responsive mobile viewport", async ({
    page,
  }) => {
    const unauthorizedResponses: number[] = [];
    page.on("response", (res) => {
      if (res.status() === 401) unauthorizedResponses.push(res.status());
    });

    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto("/dashboard");
    await expect(page.getByText("Public Viewer")).toBeVisible();
    await expect(page.getByRole("button", { name: /Read-Only/i })).toBeVisible();
    await expect(page.getByRole("button", { name: "Run Reconciliation" })).toHaveCount(0);

    await page.goto("/ingestion");
    await expect(page.getByText("Public Viewer Mode:")).toBeVisible();
    await expect(page.getByRole("button", { name: "Upload & Ingest" })).toHaveCount(0);

    expect(unauthorizedResponses).toEqual([]);
  });
});
