"use client";

import { Button } from "@/components/ui";
import { useI18n } from "@/i18n/context";

export default function Crash({ reset }: { reset: () => void }) {
  const { t } = useI18n();
  return (
    <main id="main" className="mx-auto grid min-h-dvh max-w-md content-center gap-4 p-6">
      <h1 className="text-2xl font-semibold">{t.crash.title}</h1>
      <p className="text-soft">{t.crash.text}</p>
      <div>
        <Button onClick={reset}>{t.retry}</Button>
      </div>
    </main>
  );
}
