import { expect, test } from "@playwright/test";

const ROUTES = [
  "/dashboard",
  "/exceptions",
  "/investigations",
  "/ingestion",
  "/data-quality",
  "/financials",
  "/audit",
  "/settings",
];

test("all primary operational routes render without console errors", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));

  for (const route of ROUTES) {
    await page.goto(route);
    await expect(page.locator("h1")).toBeVisible();
  }

  expect(errors).toEqual([]);
});
