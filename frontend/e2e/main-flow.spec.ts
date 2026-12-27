import { expect, test } from "@playwright/test";
import { arabicPolicy, ask, fixture, register, texts, upload } from "./helpers";

test("upload a PDF, ask, and open the cited page", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await register(page);
  await expect(page.getByText(texts.en.chat.noDocumentsTitle)).toBeVisible();

  await upload(page, fixture("sample-policy.pdf"));
  await expect(page.getByText("4 pages")).toBeVisible();

  await page.getByRole("link", { name: "Chat", exact: true }).click();
  await ask(page, "How many days of annual leave per year?");
  const citation = page.getByRole("button", { name: "Source 1: sample-policy.pdf, page 3" });
  await expect(citation).toBeVisible();
  await expect(page).toHaveURL(/\/en\/app\/chat\?c=/);

  await citation.click();
  const source = page.getByRole("complementary", { name: "Source" });
  await expect(source.getByText("Page 3", { exact: true })).toBeVisible();
  await expect(source.getByText(/25 days of annual leave/)).toBeVisible();
  const link = source.getByRole("link", { name: "Open page 3 of the PDF" });
  const href = await link.getAttribute("href");
  expect(href).toMatch(/\/file#page=3$/);
  const file = await page.request.get(href!);
  expect(file.headers()["content-type"]).toBe("application/pdf");
  await page.keyboard.press("Escape");
  await expect(source).toBeHidden();
  await expect(citation).toBeFocused();

  await page.getByRole("button", { name: "Copy" }).click();
  const copied = await page.evaluate(() => navigator.clipboard.readText());
  expect(copied).toContain("[1] sample-policy.pdf, Page 3");

  const helpful = page.getByRole("button", { name: "Helpful", exact: true });
  await helpful.click();
  await expect(helpful).toHaveAttribute("aria-pressed", "true");
  await page.reload();
  await expect(helpful).toHaveAttribute("aria-pressed", "true");

  await page.getByRole("link", { name: "New chat" }).click();
  await expect(page.getByText(texts.en.chat.emptyTitle)).toBeVisible();
  await ask(page, "Who won the football world cup?");
  await expect(page.locator("main article").getByText(/could not find an answer/)).toBeVisible();

  await page.getByRole("link", { name: "Dashboard" }).click();
  const value = (label: string) =>
    page.locator("dl > div").filter({ hasText: label }).locator("dd").first();
  await expect(value("Questions")).toHaveText("2");
  await expect(value("Answered")).toHaveText("50%");
  await expect(value("Helpful ratings")).toHaveText("1 of 1");
  await expect(value("Documents")).toHaveText("1");
  await expect(page.getByRole("main").getByText("Who won the football world cup?")).toBeVisible();
});

test("the same in Arabic, from right to left", async ({ page }) => {
  const t = texts.ar;
  await register(page, "ar");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await upload(page, arabicPolicy, "ar");
  await page.getByRole("link", { name: t.nav.chat, exact: true }).click();
  await ask(page, "كم يوما الإجازة السنوية؟", "ar");
  const citation = page.locator("article button").filter({ hasText: /^1$/ }).first();
  await citation.click();
  const source = page.getByRole("complementary", { name: t.chat.sourceTitle });
  await expect(source.locator("mark")).toContainText("الإجازة");

  const chat = await page.getByRole("region", { name: t.chat.title }).boundingBox();
  const panel = await source.boundingBox();
  const menu = await page.getByRole("navigation", { name: t.nav.label }).boundingBox();
  expect(menu!.x).toBeGreaterThan(chat!.x);
  expect(panel!.x).toBeLessThan(chat!.x);

  await page.getByRole("link", { name: t.chat.newChat }).click();
  await expect(page.getByText(t.chat.emptyTitle)).toBeVisible();
  await ask(page, "من فاز بكأس العالم؟", "ar");
  await expect(page.locator("main article").getByText(/لم أ/)).toBeVisible();

  await expect(page).toHaveURL(/\/ar\/app\/chat\?c=/);
  // The other language keeps the page.
  await page.getByRole("link", { name: "English" }).click();
  await expect(page).toHaveURL(/\/en\/app\/chat\?c=/);
  await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
});

test("chat history can be reopened and deleted", async ({ page }) => {
  await register(page);
  await upload(page, fixture("sample-policy.pdf"));
  await page.goto("/en/app/chat");
  await ask(page, "When does the office open?");
  const inHistory = page.getByRole("link", { name: "When does the office open?" });
  await expect(inHistory).toBeVisible();
  await page.getByRole("link", { name: "New chat" }).click();
  await expect(page.getByText(texts.en.chat.emptyTitle)).toBeVisible();
  await inHistory.click();
  await expect(page.locator("article")).toHaveCount(1);
  await page.getByRole("button", { name: "Delete chat: When does the office open?" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete chat" }).click();
  await expect(page.getByText(texts.en.chat.emptyTitle)).toBeVisible();
  await expect(inHistory).toHaveCount(0);
});

test("a deleted document leaves the answer but not its text", async ({ page }) => {
  await register(page);
  await upload(page, fixture("sample-policy.pdf"));
  await page.goto("/en/app/chat");
  await ask(page, "When must travel receipts be submitted?");
  await expect(page).toHaveURL(/\?c=/);
  const chat = page.url();
  await page.getByRole("link", { name: "Documents", exact: true }).click();
  await page.getByRole("button", { name: "Delete sample-policy.pdf" }).click();
  await page.getByRole("button", { name: "Delete document" }).click();
  await expect(page.getByText(texts.en.documents.emptyTitle)).toBeVisible();
  await page.goto(chat);
  await page.getByRole("button", { name: /^Source 1/ }).click();
  await expect(page.getByText(texts.en.chat.sourceDeleted)).toBeVisible();
});

test("files can be dropped, and refused files explain why", async ({ page }) => {
  await register(page);
  await page.goto("/en/app/documents");
  await expect(page.getByText(texts.en.documents.emptyTitle)).toBeVisible();
  const files = await page.evaluateHandle(() => {
    const data = new DataTransfer();
    data.items.add(new File(["Parking costs 5 dirhams."], "parking.txt"));
    data.items.add(new File(["x"], "photo.png"));
    data.items.add(new File(["Not a real PDF"], "broken.pdf"));
    return data;
  });
  const box = page.getByText(texts.en.documents.drop);
  await box.dispatchEvent("dragover", { dataTransfer: files });
  await expect(page.getByText(texts.en.documents.dropNow)).toBeVisible();
  await page.getByText(texts.en.documents.dropNow).dispatchEvent("drop", { dataTransfer: files });
  await expect(page.getByRole("link", { name: "Open parking.txt" })).toBeVisible();
  const refused = page.getByRole("listitem").filter({ hasText: "photo.png" });
  await expect(refused).toContainText(texts.en.errors.codes.unsupported_file_type!);
  await expect(page.getByRole("listitem").filter({ hasText: "broken.pdf" })).toContainText(
    /does not match|supported|damaged/,
  );
  await page.getByRole("button", { name: "Dismiss: photo.png" }).click();
  await expect(refused).toHaveCount(0);
});
