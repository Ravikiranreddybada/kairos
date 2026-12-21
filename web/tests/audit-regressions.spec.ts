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
