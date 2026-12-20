import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { signIn } from "./workspace-sign-in";

test.beforeEach(async ({ page }) => {
  // The normal test workspace is signed out of Neon; account tests override this route.
  await page.route("**/neon-auth/get-session", (route) => route.fulfill({ json: null }));
});

const routes = [
  ["Overview", "/#/", /^Store S01$/],
  ["Forecasts", "/#/forecasts", /Forecasts at S01/],
  ["Inventory", "/#/inventory", /Inventory at S01/],
  ["Decisions", "/#/decisions", /^Decisions$/],
  ["Copilot", "/#/copilot", /Ask about any SKU or store/],
  ["SKU", "/#/sku/S01/SKU001", /SKU001/],
  ["Sign in", "/#/sign-in", /Sign in to Kairos/],
] as const;

for (const { width, height, theme } of [
  { width: 375, height: 812, theme: "light" },
  { width: 768, height: 1024, theme: "light" },
  { width: 1440, height: 900, theme: "dark" },
] as const) {
  test(`workspace pages at ${width}px in ${theme} mode`, async ({ page }, info) => {
    test.setTimeout(120_000);
    await page.setViewportSize({ width, height });
    await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
    await page.addInitScript((mode) => {
      if (location.protocol === "http:") localStorage.setItem("kairos.theme", mode);
    }, theme);
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => { if (message.type() === "error") errors.push(message.text()); });
    page.on("response", (response) => { if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`); });

    for (const [name, url, heading] of routes) {
      await test.step(name, async () => {
        if (name === "Overview") {
          await page.goto(url);
          await signIn(page);
        } else if (name === "Sign in") {
          await page.getByRole("button", { name: "Sign out", exact: true }).click();
        } else {
          await page.evaluate((hash) => { window.location.hash = hash; }, url.slice(1));
        }
        await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
        await page.waitForLoadState("networkidle");
        for (const selector of ["html", "main"]) {
          const fits = await page.locator(selector).evaluate((node) => node.scrollWidth <= node.clientWidth + 1);
          expect.soft(fits, `${name} ${selector} has horizontal overflow`).toBeTruthy();
        }
        await page.screenshot({ path: info.outputPath(`${name.toLowerCase().replaceAll(" ", "-")}.png`) });
        const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
        expect.soft(result.violations.map(({ id, nodes }) => ({ id, nodes: nodes.map(({ html, failureSummary }) => ({ html, failureSummary })) })), name).toEqual([]);
      });
    }
    expect(errors).toEqual([]);
  });
}
