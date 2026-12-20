import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  // The normal test workspace is signed out of Neon; account tests override this route.
  await page.route("**/neon-auth/get-session", (route) => route.fulfill({ json: null }));
});

async function signIn(page: Page, key: string) {
  await page.getByRole("link", { name: "Sign in" }).click();
  await page.getByText("Use a workspace key or access token").click();
  await page.getByLabel("Credential", { exact: true }).fill(key);
  await page.getByRole("button", { name: "Sign in with key" }).click();
  await expect(page.getByRole("heading", { name: "Decisions", exact: true })).toBeVisible();
}

test("public demo stays read-only and shows the forecast data date", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Explore the read-only demo" }).click();
  await expect(page.getByText(/Forecast data as of .+ \d{4}/)).toBeVisible();
  const write = await page.request.post("/v1/decisions/proposals", {
    data: { store_id: "S01", sku_id: "SKU001" },
  });
  expect(write.status()).toBe(403);
  const storePicker = page.getByRole("button", { name: /Change store/ });
  await storePicker.click();
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("menuitemradio", { name: "Store S01" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(storePicker).toBeFocused();
  await page.keyboard.press("Tab");
  await page.getByRole("link", { name: "Skip to content" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
});

test("phone navigation and SKU loading states", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/decisions");
  await expect(page.getByRole("heading", { name: "Decisions", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Copilot", exact: true })).toBeInViewport();
  await page.getByRole("link", { name: "Copilot", exact: true }).click();
  await expect(page.getByRole("list", { name: "Suggested questions" })).toBeVisible();
  await expect(page.getByLabel("Ask Kairos")).toBeInViewport();
  await page.goto("/#/sku/S01/SKU999");
  await expect(page.getByText("Store or SKU unavailable")).toBeVisible();
  const size = await page.getByRole("main").evaluate((main) => ({ client: main.clientWidth, scroll: main.scrollWidth }));
  expect(size.scroll).toBeLessThanOrEqual(size.client + 1);
});

test("planner and approver complete an order and export CSV", async ({ page }) => {
  await page.goto("/#/decisions");
  await signIn(page, "dev-key");
  const worklist = await page.request.get("/v1/inventory/worklist/S01");
  const item = (await worklist.json()).items.find((row: { should_order: boolean }) => row.should_order);
  expect(item).toBeTruthy();
  await page.goto(`/#/sku/S01/${item.sku_id}`, { waitUntil: "commit" });
  // A full navigation clears in-memory credentials. Navigate within the SPA after signing back in.
  if (!(await page.getByRole("button", { name: "Sign out" }).isVisible())) {
    await signIn(page, "dev-key");
    await page.evaluate((sku: string) => { window.location.hash = `#/sku/S01/${sku}`; }, item.sku_id);
  }
  await page.getByRole("button", { name: "Propose this order" }).click();
  const confirmation = page.getByText(/Proposed PO-/);
  await expect(confirmation).toBeVisible();
  const id = (await confirmation.innerText()).match(/PO-[a-f0-9]+/)![0];
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByText("Use a workspace key or access token").click();
  await page.getByLabel("Credential", { exact: true }).fill("dev-approver-key");
  await page.getByRole("button", { name: "Sign in with key" }).click();
  const order = page.getByRole("row").filter({ hasText: id });
  await order.getByRole("button", { name: "Approve" }).click();
  await order.getByRole("button", { name: "Confirm" }).click();
  await expect(order.getByText("Approved", { exact: true })).toBeVisible();
  const download = page.waitForEvent("download");
  await order.getByRole("button", { name: "Export CSV" }).click();
  expect((await download).suggestedFilename()).toBe(`${id}.csv`);
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByText("Use a workspace key or access token").click();
  await page.getByLabel("Credential", { exact: true }).fill("dev-key");
  await page.getByRole("button", { name: "Sign in with key" }).click();
  for (const action of ["Mark ordered", "Mark received", "Record outcome"]) {
    await order.getByRole("button", { name: action }).click();
    if (action === "Record outcome") await order.getByLabel(/Actual demand/).fill("120");
    await order.getByRole("button", { name: "Confirm" }).click();
  }
  await expect(order.getByText("Received", { exact: true })).toBeVisible();
  await expect(order.getByRole("button", { name: "Record outcome" })).toHaveCount(0);
});

test("landing page passes automated accessibility checks", async ({ page }) => {
  await page.goto("/");
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  expect(result.violations).toEqual([]);
});

test("workspace admin uploads CSV, checks quality and trains through a polling interruption", async ({ page }) => {
  test.setTimeout(180_000);
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/#/decisions");
  await signIn(page, "dev-admin-key");
  await page.getByRole("link", { name: "Upload data" }).click();
  const response = await page.request.get("/v1/sales/S01/SKU001?days=7");
  expect(response.ok()).toBeTruthy();
  const sale = (await response.json()).daily.at(-1);
  const csv = `date,store_id,sku_id,units_sold,price,on_promo,stockout\n${sale.date},S01,SKU001,${sale.units_sold},${sale.price},${sale.on_promo},${sale.stockout}\n`;
  await page.getByLabel("Planning CSV files").setInputFiles({
    name: "sales-upload-test.csv", mimeType: "text/csv", buffer: Buffer.from(csv),
  });
  await page.getByRole("button", { name: "Upload and validate" }).click();
  await expect(page.getByText("sales-upload-test.csv · succeeded")).toBeVisible();
  await expect(page.getByText("1 loaded, 0 quarantined")).toBeVisible();
  const train = page.getByRole("button", { name: "Train forecast" });
  await expect(train).toBeVisible();
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(result.violations).toEqual([]);
  await page.route("**/v1/admin/jobs/*", (route) => route.abort("failed"), { times: 1 });
  await train.click();
  await expect(page.getByText("Could not check training status.", { exact: false })).toBeVisible();
  await expect(train).toBeDisabled();
  await page.getByRole("button", { name: "Retry training status" }).click();
  await expect(page.getByText(/Training finished/)).toBeVisible({ timeout: 150_000 });
  await page.getByRole("navigation", { name: "Sections" }).getByRole("link", { name: "Forecasts" }).click();
  await expect(page.getByRole("heading", { name: /Forecasts at/ })).toBeVisible();
});

test("keyboard filters, store switch, and forecast cards load through normal navigation", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/#/");
  const sections = page.getByRole("navigation", { name: "Sections" });
  await sections.getByRole("link", { name: "Forecasts" }).click();
  await expect(page.getByRole("main")).toBeFocused();
  const forecast = page.getByRole("link", { name: /SKU001.+units/ });
  await expect(forecast).toBeVisible();
  await expect(forecast).not.toHaveText(/Forecast unavailable/);
  await sections.getByRole("link", { name: "Inventory" }).click();
  const all = page.getByRole("radio", { name: "All SKUs" });
  await all.focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("radio", { name: "Order now" })).toBeChecked();
  await expect(page).toHaveURL(/view=order/);
  await expect(page.getByRole("table", { name: "Reorder worklist for S01" })).toBeVisible();
  const picker = page.getByRole("button", { name: /Change store/ });
  await picker.click();
  await page.getByRole("menuitemradio", { name: "Store S02" }).click();
  await expect(page.getByRole("table", { name: "Reorder worklist for S02" })).toBeVisible();
  await page.getByLabel("Category").selectOption({ index: 1 });
  const filter = page.getByRole("radiogroup", { name: "Filter" });
  await filter.getByRole("radio", { name: "All SKUs" }).click();
  await expect(filter.getByRole("radio", { name: "All SKUs" })).toBeChecked();
  await expect(page.getByRole("table")).toBeVisible();
});

test("worklist shows loading, explains rate limits and retries successfully", async ({ page }) => {
  let release!: () => void;
  const delayed = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/v1/inventory/worklist/S01?*view=all", async (route) => {
    await delayed;
    await route.fulfill({ status: 429, headers: { "Retry-After": "1" }, json: { detail: "rate limit" } });
  }, { times: 1 });
  await page.goto("/#/inventory");
  await expect(page.getByText("Loading the reorder worklist")).toBeVisible();
  release();
  await expect(page.getByText("Worklist unavailable", { exact: true })).toBeVisible();
  await expect(page.getByText(/Rate limit reached/)).toBeVisible();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("table", { name: "Reorder worklist for S01" })).toBeVisible();
});

test("copilot answers stock and follow-ups, then opens a new deep-linked question", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/#/copilot");
  const composer = page.getByLabel("Ask Kairos");
  await composer.fill("How many units of SKU002 are on hand at S01?");
  await composer.press("Enter");
  await expect(page.getByText(/units on hand/)).toBeVisible();
  const conversation = page.getByRole("region", { name: "Conversation" });
  await conversation.getByRole("button", { name: "Details" }).click();
  await conversation.getByRole("button", { name: "Inventory snapshot" }).click();
  await expect(conversation.getByText("Snapshot date", { exact: true })).toBeVisible();
  const followUp = page.getByLabel("Ask a follow-up");
  await followUp.fill("What about S02?");
  await followUp.press("Enter");
  await expect(conversation.getByText(/units on hand/)).toHaveCount(2);
  const question = "Is the forecast model drifting?";
  await page.evaluate((q) => { window.location.hash = `#/copilot?q=${encodeURIComponent(q)}`; }, question);
  await expect(conversation.getByRole("heading", { name: question, exact: true })).toBeVisible();
  await expect(page).toHaveURL(/#\/copilot$/);
  await expect(conversation.getByText(/series.*drifting/i).first()).toBeVisible();
});

test("planner saves a policy, can clear it, and cannot propose from a service preview", async ({ page }) => {
  await page.goto("/#/sign-in");
  await page.getByText("Use a workspace key or access token").click();
  await page.getByLabel("Credential", { exact: true }).fill("incorrect-test-key");
  await page.getByRole("button", { name: "Sign in with key" }).click();
  await expect(page.getByRole("alert")).toContainText("credentials");
  await page.getByLabel("Credential", { exact: true }).fill("dev-key");
  await page.getByRole("button", { name: "Sign in with key" }).click();
  await expect(page.getByRole("heading", { name: "Decisions", exact: true })).toBeVisible();
  const worklist = await page.request.get("/v1/inventory/worklist/S02");
  const due = (await worklist.json()).items.find((item: { should_order: boolean; order_qty: number }) => item.should_order && item.order_qty > 0);
  expect(due).toBeTruthy();
  const skuRoute = `#/sku/S02/${due.sku_id}`;
  await page.evaluate((hash) => { window.location.hash = hash; }, skuRoute);
  await expect(page.getByRole("button", { name: "Propose this order" })).toBeVisible();
  const service = page.getByRole("radiogroup", { name: "Service level" });
  await service.getByRole("radio", { name: "99%" }).check();
  await expect(page.getByText("Service level preview", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Propose this order" })).toHaveCount(0);
  await service.getByRole("radio", { name: "Saved target" }).check();

  const leadTime = page.getByLabel("Lead time (days)", { exact: true });
  await leadTime.fill("6");
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText("Planning settings saved.")).toBeVisible();
  await expect(page.getByText(/6\.0±[0-9.]+ days · safety stock costs/)).toBeVisible();
  await page.getByRole("button", { name: "Run comparison" }).click();
  await expect(page.getByText(/the simulated Kairos policy costs/)).toBeVisible();
  const history = page.getByRole("radiogroup", { name: "History window" });
  const historyLoad = page.waitForResponse((res) => res.url().includes("days=30") && res.ok());
  await history.getByRole("radio", { name: "30 d" }).check();
  await historyLoad;
  const delay = page.getByRole("slider", { name: "Supplier delay" });
  await delay.focus();
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowRight");
  await expect(delay).toHaveAttribute("aria-valuetext", "+1 day");
  await leadTime.fill("");
  const saved = page.waitForResponse((res) => res.request().method() === "PUT" && res.url().includes("/inventory/settings/") && res.ok());
  await page.getByRole("button", { name: "Save settings" }).click();
  expect((await (await saved).json()).lead_time_days).toBeNull();
  await expect(leadTime).toHaveValue("");
});

test("approver can reject a proposal with a reason on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/#/decisions");
  await signIn(page, "dev-key");
  const worklist = await page.request.get("/v1/inventory/worklist/S03");
  const due = (await worklist.json()).items.find((item: { should_order: boolean; order_qty: number }) => item.should_order && item.order_qty > 0);
  expect(due).toBeTruthy();
  await page.evaluate((sku) => { window.location.hash = `#/sku/S03/${sku}`; }, due.sku_id);
  await page.getByRole("button", { name: "Propose this order" }).click();
  const confirmation = page.getByText(/Proposed PO-/);
  await expect(confirmation).toBeVisible();
  const orderId = (await confirmation.innerText()).match(/PO-[a-f0-9]+/)![0];
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByText("Use a workspace key or access token").click();
  await page.getByLabel("Credential", { exact: true }).fill("dev-approver-key");
  await page.getByRole("button", { name: "Sign in with key" }).click();
  const order = page.getByRole("row").filter({ hasText: orderId });
  await order.getByRole("button", { name: "Reject" }).click();
  await order.getByLabel("Rejection reason").fill("   ");
  await order.getByRole("button", { name: "Confirm" }).click();
  await expect(order.getByRole("alert")).toContainText("Enter a reason");
  await order.getByLabel("Rejection reason").fill("Supplier order already placed");
  await order.getByRole("button", { name: "Confirm" }).click();
  await expect(order.getByText("Rejected", { exact: true })).toBeVisible();
});

test("history chart puts sales and the forecast for the same day on one keyboard-readable point", async ({ page }) => {
  const served = await page.request.get("/v1/forecast/S01/SKU001");
  const firstDay = (await served.json()).daily[0].date;
  await page.route("**/v1/sales/S01/SKU001?*", async (route) => {
    const upstream = await route.fetch();
    const body = await upstream.json();
    body.daily.push({ date: firstDay, units_sold: 77, stockout: false, on_promo: false, price: 1 });
    await route.fulfill({ response: upstream, json: body });
  });
  await page.goto("/#/sku/S01/SKU001");
  const chart = page.getByRole("group", { name: /Daily units sold and forecast/ });
  const data = chart.getByRole("status");
  await expect(async () => {
    await chart.blur();
    await chart.focus();
    await expect(data).toContainText("77 sold", { timeout: 300 });
    await expect(data).toContainText(/\d+ forecast/, { timeout: 300 });
  }).toPass();
  await chart.press("ArrowRight");
  await expect(data).not.toContainText("77 sold");
});
