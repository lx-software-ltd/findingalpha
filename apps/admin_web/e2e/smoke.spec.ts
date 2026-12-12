import { expect, test, type Page } from "@playwright/test";

async function overflows(page: Page): Promise<boolean> {
  return page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
  );
}

test("roadmap renders without horizontal scroll and the nav opens", async ({ page }, testInfo) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Owner tasks" })).toBeVisible();
  expect(await overflows(page)).toBe(false);
  if (testInfo.project.name === "phone") {
    await page.getByRole("button", { name: "Open navigation menu" }).click();
    await expect(page.getByRole("link", { name: "System" })).toBeVisible();
  } else {
    await expect(page.getByRole("link", { name: "System" })).toBeVisible();
  }
});

test("the navigation rail hides and shows", async ({ page }, testInfo) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Owner tasks" })).toBeVisible();
  const toggle = page.locator(".admin-sidebar-toggle");
  if (testInfo.project.name === "phone") {
    await expect(toggle).toBeHidden();
    await page.getByRole("button", { name: "Open navigation menu" }).click();
    await expect(page.getByRole("link", { name: "System" })).toBeVisible();
    expect(await overflows(page)).toBe(false);
    return;
  }
  const content = page.locator(".admin-content");
  await expect(page.locator(".admin-sidebar")).toBeVisible();
  await expect(page.getByRole("button", { name: "Hide navigation" })).toBeVisible();
  const shown = await content.boundingBox();
  await page.getByRole("button", { name: "Hide navigation" }).click();
  await expect(page.locator(".admin-sidebar")).toBeHidden();
  const hiddenBox = await content.boundingBox();
  expect(hiddenBox?.width ?? 0).toBeGreaterThan((shown?.width ?? 0) + 40);
  await expect.poll(() => content.evaluate((el) => getComputedStyle(el).maxWidth)).toBe("none");
  await page.goto("/system");
  await expect(page.getByRole("heading", { name: "Switches" })).toBeVisible();
  await expect(page.locator(".admin-sidebar")).toBeHidden();
  expect(await overflows(page)).toBe(false);
  await page.getByRole("button", { name: "Show navigation" }).click();
  await expect(page.getByRole("link", { name: "System" })).toBeVisible();
  await expect.poll(() => content.evaluate((el) => getComputedStyle(el).maxWidth)).toBe("1180px");
  expect(await overflows(page)).toBe(false);
});

test("methodology lists owner-accepted factors", async ({ page }, testInfo) => {
  await page.goto("/methodology");
  await expect(page.getByRole("heading", { name: "Methodology" })).toBeVisible();
  await expect(page.getByText("Status owner_accepted").first()).toBeVisible();
  await expect(page.getByText("Owner accepted")).toBeVisible();
  await expect(page.getByText(/Winsorise at ±3 standard deviations/)).toBeVisible();
  await expect(page.getByText(/Register hash abc123abc123abcd/)).toBeVisible();
  if (testInfo.project.name === "desktop") {
    await expect(page.getByText("No book in the knowledge base defines it.")).toBeVisible();
  } else {
    await page.getByRole("button", { name: "Accruals" }).click();
    await expect(page.locator(".admin-expand.is-open")).toContainText("No book in the knowledge base defines it.");
  }
  if (testInfo.project.name === "phone") {
    await expect(
      page.locator("td[data-column='name'] .admin-table-cell-meta").filter({ hasText: "NOPAT_ttm / average(investedCapital)" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Return on invested capital" }).click();
    await expect(page.locator(".admin-expand.is-open")).toContainText("maxTaxRate 0.35");
  }
  expect(await overflows(page)).toBe(false);
});

test("screen shows the shortlist and the equity curves", async ({ page }, testInfo) => {
  await page.goto("/screen");
  await expect(page.getByRole("heading", { name: "Screen" })).toBeVisible();
  const aaa = page.getByRole("row", { name: /AAA/ });
  await expect(aaa).toBeVisible();
  if (testInfo.project.name === "phone") {
    const sort = page.getByLabel("Sort", { exact: true });
    await expect(sort).toBeVisible();
    await expect(page.locator("td[data-column='symbol'] .admin-table-cell-meta").first()).toContainText("Rank 1");
    await sort.selectOption("symbol:desc");
    await expect.poll(async () => {
      const bbb = await page.getByRole("row", { name: /BBB/ }).boundingBox();
      const top = await aaa.boundingBox();
      return bbb !== null && top !== null && bbb.y < top.y;
    }).toBe(true);
    await page.getByRole("button", { name: "AAA" }).click();
    await expect(page.getByRole("button", { name: "AAA" })).toHaveAttribute("aria-expanded", "true");
    await expect(page.locator(".admin-expand.is-open")).toContainText("Quality: 0.40");
    await expect(page.locator(".admin-expand.is-open")).toContainText("Sector: tech");
  }
  if (testInfo.project.name === "desktop") {
    await expect(page.getByLabel("Sort", { exact: true })).toBeHidden();
    const date = await page.getByLabel("Date").boundingBox();
    expect(date?.width ?? 999).toBeLessThan(220);
    await page.getByRole("button", { name: "Sort by Symbol" }).click();
    await page.getByRole("button", { name: /Sorted by Symbol, ascending/ }).click();
    await expect.poll(async () => {
      const bbb = await page.getByRole("row", { name: /BBB/ }).boundingBox();
      const top = await aaa.boundingBox();
      return bbb !== null && top !== null && bbb.y < top.y;
    }).toBe(true);
  }
  await page.getByRole("tab", { name: "Backtest" }).click();
  await expect(page.getByRole("img", { name: "Backtest equity curves" })).toBeVisible();
  await expect(page.getByText("Hit rate")).toBeVisible();
  if (testInfo.project.name === "phone") {
    const meta = page.locator("td[data-column='period'] .admin-table-cell-meta").first();
    await expect(meta).toBeVisible();
    await expect(meta).toContainText("CAGR");
    await expect(meta).toContainText("Full");
  }
  expect(await overflows(page)).toBe(false);
});

test("knowledge base shows the sync and a question", async ({ page }) => {
  await page.goto("/knowledge-base");
  await expect(page.getByRole("heading", { name: "Knowledge base" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Sync now" })).toBeVisible();
  await expect(page.getByText("q01")).toBeVisible();
  await page.getByRole("button", { name: "Sync now" }).click();
  await expect(page.getByText("Start a knowledge base sync?")).toBeVisible();
  await page.getByRole("button", { name: "Sync", exact: true }).click();
  await expect(page.getByRole("status")).toHaveText("Sync requested.");
  expect(await overflows(page)).toBe(false);
});

test("theses and costs show a case and the month total", async ({ page }) => {
  await page.goto("/theses");
  await expect(page.getByRole("heading", { name: "Theses" })).toBeVisible();
  await page.getByRole("button", { name: /AAA buy/ }).click();
  await expect(page.getByText("Own the business for one to three years.")).toBeVisible();
  await expect(page.getByText("K1 quality.pdf 12")).toBeVisible();
  await page.getByRole("tab", { name: "Committee runs" }).click();
  await expect(page.getByText("succeeded")).toBeVisible();
  await page.getByRole("tab", { name: "Proposals" }).click();
  await expect(page.getByText(/Raise the floor/)).toBeVisible();
  await page.goto("/costs");
  await expect(page.getByRole("heading", { name: "Costs" })).toBeVisible();
  await expect(page.getByRole("progressbar", { name: "Month total" })).toBeVisible();
  await expect(page.getByText("$13.01 of $45.00")).toBeVisible();
  expect(await overflows(page)).toBe(false);
});

test("holds keeps the veto control inside the phone viewport", async ({ page }, testInfo) => {
  await page.goto("/holds");
  await expect(page.getByRole("heading", { name: "Holds" })).toBeVisible();
  await expect(page.getByText("December 7, 2026 at 10:45pm HKT")).toBeVisible();
  const veto = page.getByRole("button", { name: "Veto" });
  await expect(veto).toBeVisible();
  expect(await overflows(page)).toBe(false);
  if (testInfo.project.name === "phone") {
    const scroller = page.locator(".table-responsive");
    await scroller.evaluate((el) => {
      el.scrollLeft = el.scrollWidth;
    });
    const box = await veto.boundingBox();
    const note = page.getByRole("textbox", { name: "Veto note for AAA" });
    const noteBox = await note.boundingBox();
    const width = page.viewportSize()?.width ?? 0;
    expect(box).not.toBeNull();
    expect(noteBox).not.toBeNull();
    expect(noteBox!.width).toBeGreaterThan(120);
    expect(noteBox!.x).toBeGreaterThanOrEqual(0);
    expect(box!.x).toBeGreaterThanOrEqual(0);
    expect(box!.x + box!.width).toBeLessThanOrEqual(width + 1);
  }
});

test("system shows the three tables", async ({ page }, testInfo) => {
  await page.goto("/system");
  await expect(page.getByRole("heading", { name: "Switches" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Jobs" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Recent runs" })).toBeVisible();
  await expect(page.getByText("Broker mode")).toBeVisible();
  if (testInfo.project.name === "phone") {
    const switchName = await page.locator("td[data-column='name']").first().boundingBox();
    expect(switchName?.width ?? 0).toBeGreaterThan(180);
    const jobName = await page.locator("td[data-column='job']").first().boundingBox();
    expect(jobName?.width ?? 0).toBeGreaterThan(140);
    const rotation = page.locator("tr", { hasText: "rotation" });
    await expect(rotation.locator(".admin-table-cell-meta").filter({ hasText: "expires" })).toBeVisible();
    await expect(rotation.locator(".admin-table-cell-meta").filter({ hasText: "operate" })).toBeVisible();
    await expect(rotation.locator(".admin-table-cell-meta").filter({ hasText: "Last used" })).toBeVisible();
    await expect(page.locator("td[data-column='name'] .admin-table-cell-meta").filter({ hasText: "redeploy" }).first()).toBeVisible();
    const ingest = page.locator("tr", { hasText: "ingest_daily" }).first();
    await expect(ingest.locator(".admin-table-cell-meta").filter({ hasText: "0 12" })).toBeVisible();
    await expect(ingest.locator(".admin-table-cell-meta").filter({ hasText: "ms" })).toBeVisible();
    await expect(page.locator("section[aria-label='Recent runs'] .admin-table-cell-meta").first()).toContainText("2026");
    await expect(page.locator("tr", { hasText: "ingest_daily" }).locator(".admin-table-cell-meta").last()).toContainText("timeout");
  }
  expect(await overflows(page)).toBe(false);
});
