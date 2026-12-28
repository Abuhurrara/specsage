import type { Metadata } from "next";
import { isLang, type Dictionary } from "@/i18n/config";
import { dictionaries } from "@/i18n/dictionaries";

export async function pageTitle(
  params: Promise<{ lang: string }>,
  title: (t: Dictionary) => string,
): Promise<Metadata> {
  const { lang } = await params;
  return isLang(lang) ? { title: title(dictionaries[lang]) } : {};
}
