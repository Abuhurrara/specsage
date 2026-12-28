import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import {
  arabicPolicy,
  ask,
  expectNoSidewaysScroll,
  fixture,
  register,
  texts,
  upload,
  type Lang,
} from "./helpers";

async function check(page: Page, name: string) {
  await expect(page.getByRole("status").getByText(/Loading|جارٍ التحميل/)).toHaveCount(0);
  await page.evaluate(() =>
    Promise.allSettled(
      document
        .getAnimations()
        .filter((animation) => animation.effect?.getComputedTiming().iterations !== Infinity)
        .map((animation) => animation.finished),
    ),
  );
  await expectNoSidewaysScroll(page);
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map(({ id, nodes }) => [id, nodes.map((n) => n.html)])).toEqual([]);
  if (process.env.E2E_SCREENSHOTS) {
    await page.screenshot({ path: `${process.env.E2E_SCREENSHOTS}/${name}.png` });
  }
}

const sizes = { phone: { width: 360, height: 740 }, desktop: { width: 1360, height: 860 } };

for (const lang of ["en", "ar"] as Lang[]) {
  for (const [size, viewport] of Object.entries(sizes)) {
    test(`every page is accessible and fits: ${lang}, ${size}`, async ({ page }) => {
      test.setTimeout(90_000);
      const t = texts[lang];
      const name = (step: string) => `${lang}-${size}-${step}`;
      await page.setViewportSize(viewport);
      for (const path of ["", "/login", "/register", "/invite", "/missing"]) {
        await page.goto(`/${lang}${path}`);
        await check(page, name(path.slice(1) || "landing"));
      }
      await register(page, lang);
      await expect(page.getByText(t.chat.noDocumentsTitle)).toBeVisible();
      await check(page, name("chat-empty"));
      await page.goto(`/${lang}/app/dashboard`);
      await expect(page.getByText(t.dashboard.noQuestions)).toBeVisible();
      await check(page, name("dashboard-empty"));

      const file = lang === "ar" ? arabicPolicy : fixture("sample-policy.pdf");
      await upload(page, file, lang);
      await check(page, name("documents"));
      await page.goto(`/${lang}/app/chat`);
      const known =
        lang === "ar" ? "كم يوما الإجازة السنوية؟" : "How many days of annual leave per year?";
      await ask(page, known, lang);
      const chip = page.locator("article button").filter({ hasText: /^1$/ }).first();
      await expect(chip).toBeVisible();
      await ask(page, lang === "ar" ? "من فاز بكأس العالم؟" : "Who won the world cup?", lang);
      await expect(page.locator("main article")).toHaveCount(2);
      await expect(page.locator("main article[aria-busy]")).toHaveCount(0);
      await chip.click();
      await expect(page.locator("mark.highlight").last()).toBeVisible();
      await check(page, name("chat"));
      await page.keyboard.press("Escape");
      for (const path of ["dashboard", "settings"]) {
        await page.goto(`/${lang}/app/${path}`);
        await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
        if (path === "dashboard") await page.locator('[aria-describedby="chart-hint"]').focus();
        await check(page, name(path));
      }
    });
  }
}

test("menu on a phone", async ({ page }) => {
  await page.setViewportSize(sizes.phone);
  await register(page);
  await page.getByRole("button", { name: "Menu" }).click();
  await check(page, "en-phone-menu");
  await page.getByRole("dialog").getByRole("link", { name: "Documents", exact: true }).click();
  await expect(page).toHaveURL("/en/app/documents");
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("errors are explained and can be retried", async ({ page }) => {
  await register(page);
  await upload(page, fixture("sample-policy.pdf"));
  await page.goto("/en/app/chat");

  // Refused before it started: the question returns to the box.
  await page.route("**/api/v1/ask/stream", (route) =>
    route.fulfill({
      status: 429,
      headers: { "retry-after": "30" },
      json: { error: { code: "too_many_requests", message: "" } },
    }),
  );
  await ask(page, "When does the office open?");
  await expect(page.getByRole("alert").first()).toHaveText(
    "Too many requests. Try again in 30 seconds.",
  );
  await expect(page.getByLabel(texts.en.chat.placeholder)).toHaveValue(
    "When does the office open?",
  );

  // The connection drops.
  await page.unroute("**/api/v1/ask/stream");
  await page.route("**/api/v1/ask/stream", (route) => route.abort());
  await page.getByRole("button", { name: "Send question" }).click();
  await expect(page.getByRole("alert").first()).toHaveText(texts.en.errors.network);
  await page.unroute("**/api/v1/ask/stream");
  await page.getByRole("button", { name: "Send question" }).click();
  await expect(page.getByRole("button", { name: /^Source 1/ }).first()).toBeVisible();

  // A list that fails to load.
  await page.route("**/api/v1/documents?*", (route) => route.abort());
  await page.goto("/en/app/documents");
  await expect(page.getByRole("alert").first()).toContainText(texts.en.errors.network);
  await page.unroute("**/api/v1/documents?*");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("link", { name: "Open sample-policy.pdf" })).toBeVisible();
});

test("a stopped or cut-off answer can be asked again", async ({ page }) => {
  await register(page);
  await upload(page, fixture("sample-policy.pdf"));
  await page.goto("/en/app/chat");
  const question = "When does the office open?";

  await page.route("**/api/v1/ask/stream", () => {}); // never answers
  await ask(page, question);
  await page.getByRole("button", { name: "Stop" }).click();
  await expect(page.getByLabel(texts.en.chat.placeholder)).toHaveValue(question);
  await expect(page.getByText(texts.en.errors.network)).toHaveCount(0);

  await page.unroute("**/api/v1/ask/stream");
  await page.getByRole("button", { name: "Send question" }).click();
  await expect(page).toHaveURL(/\?c=/);
  const id = new URL(page.url()).searchParams.get("c");

  // The server stored the question, but the connection ended before the answer did.
  await page.route("**/api/v1/ask/stream", (route) =>
    route.fulfill({
      contentType: "text/event-stream",
      body: `event: progress\ndata: {"stage":"searching","conversation_id":"${id}"}\n\n`,
    }),
  );
  await page.route(`**/api/v1/conversations/${id}`, async (route) => {
    const response = await route.fetch();
    const chat = await response.json();
    chat.messages.push({ ...chat.messages[0], id: "unanswered", content: "Is there parking?" });
    await route.fulfill({ response, json: chat });
  });
  await ask(page, "Is there parking?");
  await expect(page.getByText(texts.en.chat.failed)).toBeVisible();
  await expect(page.getByText(texts.en.errors.network)).toBeVisible();
  await page.unrouteAll();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.locator("main article")).toHaveCount(2);
  await expect(page.getByText(texts.en.chat.failed)).toHaveCount(0);
});

test("a missing AI key is explained", async ({ page }) => {
  await page.route("**/api/v1/me", async (route) => {
    const response = await route.fetch();
    if (!response.ok()) return route.fulfill({ response });
    await route.fulfill({ response, json: { ...(await response.json()), ai_configured: false } });
  });
  await register(page);
  await expect(page.getByText(texts.en.setup)).toBeVisible();
  await page.goto("/en/app/documents");
  await expect(page.getByText(texts.en.setup)).toBeVisible();
});
