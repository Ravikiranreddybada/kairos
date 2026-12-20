import { expect, type Page } from "@playwright/test";

export async function signIn(page: Page, key = "dev-read-key") {
  await expect(page.getByRole("heading", { name: "Sign in to Kairos" })).toBeVisible();
  await page.getByText("Use a workspace key or access token").click();
  await page.getByLabel("Credential", { exact: true }).fill(key);
  await page.getByRole("button", { name: "Sign in with key" }).click();
  await expect(page.getByRole("button", { name: "Sign out", exact: true })).toBeVisible();
}

export const readerHeaders = { Authorization: "KairosKey dev-read-key" };
