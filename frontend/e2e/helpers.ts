import { randomUUID } from "node:crypto";
import path from "node:path";
import { expect, type Page } from "@playwright/test";
import { ar } from "../src/i18n/ar";
import { en } from "../src/i18n/en";

export const texts = { en, ar };
export type Lang = keyof typeof texts;
export const fixture = (name: string) => path.join(__dirname, "fixtures", name);
export const arabicPolicy = path.join(__dirname, "../../backend/tests/fixtures/arabic_policy.pdf");

export async function register(page: Page, lang: Lang = "en") {
  const t = texts[lang];
  const account = { email: `${randomUUID()}@example.com`, password: randomUUID() };
  await page.goto(`/${lang}/register`);
  await page.getByLabel(t.auth.email).fill(account.email);
  await page.getByLabel(t.auth.password, { exact: true }).fill(account.password);
  await page.getByLabel(t.auth.workspaceName).fill("Sample Company");
  await page.getByRole("button", { name: t.auth.signUp }).click();
  await expect(page).toHaveURL(`/${lang}/app/chat`);
  return account;
}

export async function upload(page: Page, file: string, lang: Lang = "en") {
  const t = texts[lang];
  await page.goto(`/${lang}/app/documents`);
  await expect(page.getByText(t.documents.emptyTitle)).toBeVisible();
  await page.locator('input[type="file"]').setInputFiles(file);
  await expect(page.getByText(t.documents.status.ready, { exact: true })).toBeVisible({
    timeout: 20_000,
  });
}

export async function ask(page: Page, question: string, lang: Lang = "en") {
  const t = texts[lang];
  await page.getByLabel(t.chat.placeholder).fill(question);
  await page.getByRole("button", { name: t.chat.send }).click();
}

export async function expectNoSidewaysScroll(page: Page) {
  // Scrolling areas inside the page count as well. Tables may scroll, which is why they are regions.
  const wide = await page.evaluate(() =>
    [document.documentElement, ...document.querySelectorAll("body *:not([role=region])")]
      .filter((element) => {
        const { overflowX } = getComputedStyle(element);
        const scrolls = element === document.documentElement || /auto|scroll/.test(overflowX);
        return scrolls && element.scrollWidth > element.clientWidth + 1;
      })
      .map((element) => element.outerHTML.slice(0, 120)),
  );
  expect(wide, `${page.url()} is wider than the screen`).toEqual([]);
}
