import { describe, expect, it } from "vitest";
import { ar } from "./ar";
import { count, fill } from "./config";
import { en } from "./en";

/** Every text with its path. Plural forms differ between languages, so they count as one. */
function texts(value: unknown, path = ""): [string, string][] {
  if (typeof value === "string") return [[path, value]];
  if (path && value && typeof value === "object" && "other" in value) {
    return [[path, String(value.other)]];
  }
  return Object.entries(value as object).flatMap(([key, item]) => texts(item, `${path}.${key}`));
}

describe("translations", () => {
  const arabic = new Map(texts(ar));

  it("cover the same texts", () => {
    expect([...arabic.keys()].sort()).toEqual(
      texts(en)
        .map(([path]) => path)
        .sort(),
    );
  });

  it("use the same placeholders", () => {
    const placeholders = (text = "") => (text.match(/\{\w+\}/g) ?? []).sort();
    for (const [path, text] of texts(en)) {
      expect(placeholders(arabic.get(path)), path).toEqual(placeholders(text));
    }
  });

  it("choose the right plural form", () => {
    expect(count("en", en.documents.pages, 1)).toBe("1 page");
    expect(count("en", en.documents.pages, 30)).toBe("30 pages");
    expect(count("ar", ar.documents.pages, 1)).toBe("صفحة واحدة");
    expect(count("ar", ar.documents.pages, 2)).toBe("صفحتان");
    expect(count("ar", ar.documents.pages, 3)).toBe("3 صفحات");
    expect(count("ar", ar.documents.pages, 30)).toBe("30 صفحة");
  });

  it("keep unknown placeholders visible", () => {
    expect(fill("{a} {b}", { a: 1 })).toBe("1 {b}");
  });
});
