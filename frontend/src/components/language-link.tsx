"use client";

import { usePathname } from "next/navigation";
import { useI18n } from "@/i18n/context";

/** The same page in the other language. */
export function LanguageLink({ className = "" }: { className?: string }) {
  const { lang, t } = useI18n();
  const other = lang === "en" ? "ar" : "en";
  const path = usePathname().replace(/^\/(en|ar)/, `/${other}`);
  return (
    // A full page load, because the direction and language of the whole document change.
    <a
      href={path}
      hrefLang={other}
      lang={other}
      onClick={(event) => {
        event.currentTarget.href = path + window.location.search + window.location.hash;
      }}
      className={`hover:bg-plane inline-flex min-h-10 items-center rounded-md px-3 font-medium ${className}`}
    >
      {t.otherLanguage}
    </a>
  );
}
