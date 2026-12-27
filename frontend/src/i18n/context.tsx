"use client";

import { createContext, use, type ReactNode } from "react";
import type { Dictionary, Lang } from "./config";

const I18nContext = createContext<{ lang: Lang; t: Dictionary } | null>(null);

export function I18nProvider({
  lang,
  t,
  children,
}: {
  lang: Lang;
  t: Dictionary;
  children: ReactNode;
}) {
  return <I18nContext value={{ lang, t }}>{children}</I18nContext>;
}

export function useI18n() {
  const value = use(I18nContext);
  if (!value) throw new Error("useI18n needs an I18nProvider");
  return value;
}
