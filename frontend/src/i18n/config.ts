import type { Dictionary, Plural } from "./en";

export const languages = ["en", "ar"] as const;
export type Lang = (typeof languages)[number];

export const isLang = (value: string): value is Lang => languages.includes(value as Lang);
export const direction = (lang: Lang) => (lang === "ar" ? "rtl" : "ltr");

/** Western digits in both languages, so page numbers match the ones printed in documents. */
export const locale = (lang: Lang) => (lang === "ar" ? "ar-AE-u-nu-latn" : "en-GB");

/** Replaces {name} placeholders. */
export function fill(text: string, values: Record<string, string | number>): string {
  return text.replace(/\{(\w+)\}/g, (match, name: string) => String(values[name] ?? match));
}

/** Arabic has six plural forms, so a number and a noun cannot simply be put together. */
export function count(lang: Lang, forms: Plural, n: number): string {
  const form = forms[new Intl.PluralRules(locale(lang)).select(n)] ?? forms.other;
  return fill(form, { n: new Intl.NumberFormat(locale(lang)).format(n) });
}

/** For example "28 Dec 2026", with the month as a word because number orders differ. */
export const formatDate = (lang: Lang, value: string) =>
  new Intl.DateTimeFormat(locale(lang), {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(new Date(value));

export type { Dictionary, Plural };
