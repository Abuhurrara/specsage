"use client";

import { fill, locale } from "@/i18n/config";
import { useI18n } from "@/i18n/context";
import { ApiError } from "./api";

/** Turns an error into a sentence in the language of the page. */
export function useErrorText() {
  const { lang, t } = useI18n();
  return (error: unknown): string => {
    if (!(error instanceof ApiError)) return t.errors.unknown;
    if (error.code === "network") return t.errors.network;
    const text = t.errors.codes[error.code] ?? t.errors.unknown;
    if (!error.retryAfter || error.code === "daily_limit_reached") return text;
    const long = error.retryAfter >= 90;
    const time = new Intl.NumberFormat(locale(lang), {
      style: "unit",
      unit: long ? "minute" : "second",
      unitDisplay: "long",
    }).format(long ? Math.ceil(error.retryAfter / 60) : error.retryAfter);
    return `${text} ${fill(t.errors.retryIn, { time })}`;
  };
}
