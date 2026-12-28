import { expect, test } from "@playwright/test";
import { fixture, register, texts, upload } from "./helpers";

test("pages of the application need sign-in and return there", async ({ page, browser }) => {
  const account = await register(page);
  const other = await (await browser.newContext()).newPage();
  await other.goto("/en/app/settings");
  await expect(other).toHaveURL("/en/login?next=%2Fen%2Fapp%2Fsettings");
  await other.getByLabel("Email").fill(account.email);
  await other.getByLabel("Password", { exact: true }).fill("wrong password");
  await other.getByRole("button", { name: "Sign in" }).click();
  await expect(other.getByRole("alert").first()).toHaveText(
    texts.en.errors.codes.invalid_credentials!,
  );
  await other.getByLabel("Password", { exact: true }).fill(account.password);
  await other.getByRole("button", { name: "Sign in" }).click();
  await expect(other).toHaveURL("/en/app/settings");
  await other.getByRole("button", { name: "Sign out" }).click();
  await expect(other).toHaveURL("/en/login");
  await other.goto("/en/app/documents");
  await expect(other).toHaveURL(/\/en\/login/);
});

test("invite a member, who gets the rights of a member", async ({ page, browser }) => {
  await register(page);
  await upload(page, fixture("sample-policy.pdf"));
  await page.goto("/en/app/settings");
  await page.getByRole("button", { name: "Create invitation link" }).click();
  const link = await page.locator("code").filter({ hasText: "/invite#" }).innerText();

  const guest = await (await browser.newContext()).newPage();
  const requested: string[] = [];
  guest.on("request", (request) => requested.push(request.url()));
  await guest.goto(link);
  await guest.getByLabel("Email").fill(`${crypto.randomUUID()}@example.com`);
  await guest.getByLabel("Password", { exact: true }).fill(crypto.randomUUID());
  await guest.getByRole("button", { name: "Create an account" }).click();
  await expect(guest).toHaveURL("/en/app/chat");
  await guest.getByRole("link", { name: "Documents", exact: true }).click();
  await expect(guest.getByRole("link", { name: "Open sample-policy.pdf" })).toBeVisible();
  await expect(guest.getByRole("button", { name: /^Delete/ })).toHaveCount(0);
  await guest.getByRole("link", { name: "Settings" }).click();
  await expect(guest.getByRole("heading", { name: "Password" })).toBeVisible();
  await expect(guest.getByRole("heading", { name: "API keys" })).toHaveCount(0);

  const token = link.split("#")[1]!;
  expect(requested.filter((url) => url.split("#")[0]!.includes(token))).toEqual([]);

  const late = await (await browser.newContext()).newPage();
  await late.goto(link);
  await late.getByLabel("Email").fill(`${crypto.randomUUID()}@example.com`);
  await late.getByLabel("Password", { exact: true }).fill(crypto.randomUUID());
  await late.getByRole("button", { name: "Create an account" }).click();
  await expect(late.getByRole("alert").first()).toHaveText(
    texts.en.errors.codes.invalid_invitation!,
  );
});

test("create and revoke an API key", async ({ page, playwright, baseURL }) => {
  await register(page);
  await page.goto("/en/app/settings");
  await page.getByLabel("Key name").fill("Reports");
  await page.getByRole("button", { name: "Create key" }).click();
  const key = await page.locator("code").filter({ hasText: "specsage_" }).first().innerText();
  const program = await playwright.request.newContext({
    baseURL,
    extraHTTPHeaders: { Authorization: `Bearer ${key}` },
  });
  expect((await program.get("/api/v1/documents")).status()).toBe(200);
  await page.getByRole("button", { name: "Revoke: Reports" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Revoke" }).click();
  await expect(page.getByText("Revoked")).toBeVisible();
  expect((await program.get("/api/v1/documents")).status()).toBe(401);
});

test("change the password and keep working", async ({ page }) => {
  const account = await register(page);
  await page.goto("/en/app/settings");
  await page.getByLabel("Current password").fill(account.password);
  await page.getByLabel("New password").fill(crypto.randomUUID());
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByText(texts.en.settings.passwordChanged)).toBeVisible();
  await page.getByLabel("Workspace name").fill("شركة المثال");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "Saved" })).toBeVisible();
  await expect(page.getByRole("complementary").getByText("شركة المثال")).toBeVisible();
});
