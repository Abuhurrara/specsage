import { expect, it } from "vitest";
import { safeNext } from "./session";

it("only follows addresses inside the application", () => {
  expect(safeNext("/ar/app/documents", "en")).toBe("/ar/app/documents");
  expect(safeNext("/en/app/chat?c=0f-1", "en")).toBe("/en/app/chat?c=0f-1");
  for (const bad of [
    null,
    "",
    "https://evil.example",
    "//evil.example/en/app",
    "/en/app//evil.example\\@",
    "/en/app/../../x",
    "javascript:alert(1)",
  ]) {
    expect(safeNext(bad, "ar"), String(bad)).toBe("/ar/app/chat");
  }
});
