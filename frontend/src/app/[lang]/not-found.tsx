"use client";

import { ButtonLink } from "@/components/ui";
import { useI18n } from "@/i18n/context";

export default function NotFound() {
  const { lang, t } = useI18n();
  return (
    <main id="main" className="mx-auto grid min-h-dvh max-w-md content-center gap-4 p-6">
      <h1 className="text-2xl font-semibold">{t.notFound.title}</h1>
      <p className="text-soft">{t.notFound.text}</p>
      <div>
        <ButtonLink href={`/${lang}`}>{t.notFound.back}</ButtonLink>
      </div>
    </main>
  );
}
