import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { signIn } from "./workspace-sign-in";

test.beforeEach(async ({ page }) => {
  // The normal test workspace is signed out of Neon; account tests override this route.
  await page.route("**/neon-auth/get-session", (route) => route.fulfill({ json: null }));
});

test("unknown routes show a recovery link", async ({ page }) => {
  await page.goto("/#/unknown/page");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await page.getByRole("link", { name: "Go to Overview" }).click();
  await signIn(page);
  await expect(page.getByRole("heading", { name: "Store S01", exact: true })).toBeVisible();
});

test("oversized questions stay in the composer for editing", async ({ page }) => {
  await page.goto("/#/copilot");
  await signIn(page);
  const question = page.getByRole("textbox", { name: "Ask Kairos" });
  const oversized = "a".repeat(2001);
  await question.fill(oversized);
  await expect(page.getByRole("button", { name: "Send", exact: true })).toBeDisabled();
  await expect(page.getByText(/Shorten your question to/)).toBeVisible();
  await question.press("Enter");
  await expect(question).toHaveValue(oversized);
  await question.fill("Which SKUs at S01 carry the most stockout risk?");
  await expect(page.getByRole("button", { name: "Send", exact: true })).toBeEnabled();
});

test("account login restores on reload and logout waits for the provider", async ({ page }) => {
  // Exercise the browser and SDK against a controlled provider. Hosted Neon is verified separately.
  let signedIn = false;
  let logoutFails = true;
  let authenticatedApiCalls = 0;
  const account = {
    user: { id: "reviewer", name: "Test Reviewer", email: "reviewer@example.invalid", emailVerified: true },
    session: { id: "test-session", userId: "reviewer", token: "test-session-cookie", expiresAt: "2099-01-01T00:00:00Z" },
  };
  await page.route("**/neon-auth/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/sign-in/email")) {
      const { password } = route.request().postDataJSON();
      if (password === "incorrect-test-password") {
        return route.fulfill({ status: 401, json: { message: "Invalid email or password" } });
      }
      signedIn = true;
      return route.fulfill({ json: account });
    }
    if (path.endsWith("/get-session")) return route.fulfill({ json: signedIn ? account : null });
    if (path.endsWith("/token")) return route.fulfill({ json: { token: "test-account-token" } });
    if (path.endsWith("/sign-out")) {
      if (logoutFails) return route.fulfill({ status: 400, json: { message: "Fixture failure" } });
      signedIn = false;
      return route.fulfill({ json: { success: true } });
    }
    throw new Error(`Unexpected account request: ${path}`);
  });
  await page.route("**/v1/**", async (route) => {
    const headers = route.request().headers();
    if (headers.authorization !== "Bearer test-account-token") return route.continue();
    if (new URL(route.request().url()).pathname === "/v1/session") {
      authenticatedApiCalls++;
      return route.fulfill({ json: { tenant: "default", subject: "reviewer", scopes: ["read"] } });
    }
    headers.authorization = "KairosKey dev-read-key";
    return route.continue({ headers });
  });

  await page.goto("/#/sign-in");
  await page.getByLabel("Email", { exact: true }).fill(account.user.email);
  await page.getByLabel("Password", { exact: true }).fill("incorrect-test-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText("Invalid email or password");
  await page.getByLabel("Password", { exact: true }).fill("correct-test-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  const signOut = page.getByRole("button", { name: "Sign out", exact: true });
  await expect(signOut).toBeVisible();
  expect(authenticatedApiCalls).toBeGreaterThan(0);
  const callsBeforeReload = authenticatedApiCalls;
  await page.reload();
  await expect(signOut).toBeVisible();
  expect(authenticatedApiCalls).toBeGreaterThan(callsBeforeReload);

  await signOut.click();
  await expect(page.getByRole("alert")).toHaveText("Could not sign out. Check your connection and try again.");
  await expect(signOut).toBeVisible();
  logoutFails = false;
  await signOut.click();
  await expect(page.getByRole("heading", { name: "Sign in to Kairos" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Sign in to Kairos" })).toBeVisible();
  await expect(signOut).toHaveCount(0);
});

test("signed-out deep links and data require sign-in", async ({ page }) => {
  const workspaceRequests: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.startsWith("/v1/")) workspaceRequests.push(request.url());
  });
  for (const hash of ["#/", "#/forecasts", "#/inventory", "#/decisions", "#/copilot", "#/sku/S01/SKU001", "#/upload"]) {
    await page.goto(`/${hash}`);
    await expect(page).toHaveURL(/#\/sign-in\?next=/);
    await expect(page.getByRole("heading", { name: "Sign in to Kairos" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Sections" })).toHaveCount(0);
  }
  expect(workspaceRequests).toEqual([]);
  for (const path of ["session", "model", "forecasts/S01", "inventory/worklist/S01", "decisions/proposals"]) {
    const response = await page.request.get(`/v1/${path}`);
    expect(response.status(), path).toBe(401);
  }
  const chat = await page.request.post("/v1/agent/chat/stream", { data: { message: "Show today's stock" } });
  expect(chat.status()).toBe(401);
});

test("a new account imports its own data and can opt into the sample", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  let signedIn = false;
  let workspaceName: string | null = null;
  let imported = false;
  let published = false;
  const account = {
    user: { id: "owner", name: "Northwind Owner", email: "owner@example.invalid", emailVerified: true },
    session: { id: "setup-session", userId: "owner", token: "setup-cookie", expiresAt: "2099-01-01T00:00:00Z" },
  };
  await page.route("**/neon-auth/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/sign-in/email")) {
      signedIn = true;
      return route.fulfill({ json: account });
    }
    if (path.endsWith("/get-session")) return route.fulfill({ json: signedIn ? account : null });
    if (path.endsWith("/token")) return route.fulfill({ json: { token: "test-onboarding-token" } });
    return route.abort();
  });
  await page.route("**/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const headers = request.headers();
    const sample = headers["x-kairos-workspace"] === "demo";
    expect(headers.authorization).toBe("Bearer test-onboarding-token");
    if (path === "/v1/session") {
      return route.fulfill({ json: {
        subject: "owner", tenant: sample ? "sample-demo" : "account-owner",
        scopes: !sample && workspaceName ? ["admin", "read"] : ["read"],
        workspace: { name: sample ? null : workspaceName }, demo: sample, sample_available: true,
      } });
    }
    const quality = {
      ready_to_train: imported, coverage: { rows: imported ? 180 : 0, stores: imported ? 1 : 0, skus: imported ? 1 : 0 },
      train_blockers: imported ? [] : ["Upload sales.csv."],
    };
    if (path === "/v1/workspace") {
      workspaceName = request.postDataJSON().name;
      return route.fulfill({ status: 201, json: { name: workspaceName } });
    }
    if (path === "/v1/workspace/status") return route.fulfill({ json: { forecast_ready: published, quality, job: null } });
    if (path === "/v1/admin/ingest/csv") {
      imported = true;
      expect(request.postDataJSON().files[0].name).toBe("sales.csv");
      return route.fulfill({ json: {
        files: [{ source: "sales.csv", status: "succeeded", rows_loaded: 180, rows_quarantined: 1, reasons: { unknown_store: 1 }, detail: "" }],
        quality: { ...quality, ready_to_train: true, coverage: { rows: 180, stores: 1, skus: 1 } },
      } });
    }
    if (path === "/v1/admin/train") {
      expect(imported).toBe(true);
      return route.fulfill({ status: 202, json: { job_id: "own-forecast" } });
    }
    if (path === "/v1/admin/jobs/own-forecast") {
      published = true;
      return route.fulfill({ json: { status: "succeeded" } });
    }
    expect(sample || published, path).toBe(true);
    const storeId = sample ? "S01" : "NORTH1";
    if (path === "/v1/model") return route.fulfill({ json: {
      run_id: "20261221T000000Z", data: { rows: 180 }, demand_patterns: [{ store_id: storeId, sku_id: sample ? "SKU001" : "DRINK-7", pattern: "smooth" }],
    } });
    if (path === "/v1/catalog") return route.fulfill({ json: { stores: [{ store_id: storeId }], skus: [] } });
    if (path === "/v1/model/health") return route.fulfill({ json: {
      status: "ok", series_checked: 1, series_drifting: 0, champion_age_days: 0, worst: [],
    } });
    if (path === "/v1/forecasts/NORTH1") return route.fulfill({ json: [{
      store_id: "NORTH1", sku_id: "DRINK-7", total_units: 37,
      daily: [{ date: "2026-12-22", yhat: 37, lo: 29, hi: 45 }],
    }] });
    if (path === "/v1/anomalies") return route.fulfill({ json: { count: 0, anomalies: [] } });
    if (path === "/v1/decisions/proposals") return route.fulfill({ json: { count: 0, items: [] } });
    if (path === `/v1/inventory/worklist/${storeId}`) return route.fulfill({ json: {
      store_id: storeId, items: [], skus_checked: 1, total_at_risk: 0, total_to_order: 0,
    } });
    return route.fulfill({ json: [] });
  });
  await page.goto("/");
  await expect(page.getByRole("link", { name: "Explore the read-only demo" })).toBeVisible();
  await page.getByRole("link", { name: "Sign in to the workspace" }).click();
  await page.getByLabel("Email", { exact: true }).fill(account.user.email);
  await page.getByLabel("Password", { exact: true }).fill("correct-test-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByLabel("Workspace name").fill("Northwind");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page.getByRole("heading", { name: "Upload planning data" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Sections" })).toHaveCount(0);
  await page.getByLabel("Planning CSV files").setInputFiles({ name: "sales.csv", mimeType: "text/csv", buffer: Buffer.from("fixture") });
  await page.getByRole("button", { name: "Upload and validate" }).click();
  await expect(page.getByText("180 loaded, 1 quarantined")).toBeVisible();
  await page.getByRole("button", { name: "Generate forecast" }).click();
  await expect(page.getByRole("heading", { name: "Forecasts at NORTH1" })).toBeVisible();
  await expect(page.getByRole("link", { name: /DRINK-7.*37 units/ })).toBeVisible();

  await page.getByRole("link", { name: "Explore sample data" }).click();
  await expect(page.getByText("Sample workspace.", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Store S01", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Back to my workspace" }).click();
  await expect(page.getByText("Sample workspace.", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Store NORTH1", exact: true })).toBeVisible();
});

test("the public walkthrough stays available without workspace services", async ({ page }) => {
  const workspaceRequests: string[] = [];
  await page.route(/\/(v1|neon-auth)\//, (route) => {
    workspaceRequests.push(new URL(route.request().url()).pathname);
    return route.abort();
  });
  await page.goto("/");
  await page.getByRole("link", { name: "Explore the read-only demo" }).click();
  await expect(page.getByRole("heading", { name: "Demand forecast", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "See the reorder recommendation" }).click();
  await expect(page.getByRole("heading", { name: "Why replenish SKU011?" })).toBeVisible();
  await page.getByRole("button", { name: "Follow the order through receipt" }).click();
  await expect(page.getByRole("heading", { name: "Example decision record" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Outcome recorded" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Download upload-ready sample CSVs" })).toHaveAttribute("href", "/data/kairos-planning-sample.zip");
  expect(workspaceRequests).toEqual([]);
});

test("password recovery requests a native link and removes the callback token from the URL", async ({ page, baseURL }) => {
  let email: string | undefined;
  let redirectTo: string | undefined;
  let recovered = false;
  await page.route("**/neon-auth/request-password-reset", (route) => {
    ({ email, redirectTo } = route.request().postDataJSON());
    return route.fulfill({ json: { status: true } });
  });
  await page.route("**/neon-auth/reset-password", (route) => {
    const body = route.request().postDataJSON();
    recovered = body.token === "test-reset-token" && body.newPassword === "test-new-password";
    return route.fulfill({ json: { status: true } });
  });
  await page.goto("/#/sign-in");
  await page.getByRole("button", { name: "Forgot password?" }).click();
  await page.getByLabel("Email", { exact: true }).fill("reviewer@example.invalid");
  await page.getByRole("button", { name: "Email reset link" }).click();
  await expect(page.getByRole("status")).toContainText("a reset link is on its way");
  expect(email).toBe("reviewer@example.invalid");
  expect(redirectTo).toBe(new URL("/?reset=1", baseURL).href);

  await page.goto("/?reset=1&token=test-reset-token");
  await expect(page).toHaveURL(/\/#\/sign-in\?reset=1$/);
  await page.getByLabel("New password", { exact: true }).fill("test-new-password");
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page.getByRole("status")).toHaveText("Password changed. Sign in with the new one.");
  expect(recovered).toBe(true);
});

test("workspace-key sign-in retries once when the hosted API first times out", async ({ page }) => {
  await page.route("**/v1/session", (route) => route.fulfill({ status: 504 }), { times: 1 });
  await page.goto("/#/inventory?view=order");
  await signIn(page);
  await expect(page).toHaveURL(/#\/inventory\?view=order$/);
  await expect(page.getByRole("heading", { name: "Inventory at S01" })).toBeVisible();
});


test("Overview loading placeholders have valid accessibility semantics", async ({ page }) => {
  let release!: () => void;
  const delayed = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/v1/model", async (route) => {
    await delayed;
    await route.continue();
  });
  try {
    await page.goto("/#/");
    await signIn(page);
    await expect(page.getByText("Loading forecast coverage", { exact: true })).toBeAttached();
    const result = await new AxeBuilder({ page }).withRules(["aria-prohibited-attr"]).analyze();
    expect(result.violations).toEqual([]);
  } finally {
    release();
  }
});
