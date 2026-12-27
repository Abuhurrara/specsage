"use client";

import { TriangleAlert } from "lucide-react";
import { useI18n } from "@/i18n/context";
import { useMe } from "@/lib/session";

export function SetupNotice() {
  const { t } = useI18n();
  const { data: me } = useMe();
  if (!me || me.ai_configured) return null;
  return (
    <div className="border-edge flex gap-3 rounded-md border px-4 py-3">
      <TriangleAlert aria-hidden className="mt-0.5 size-5 shrink-0" />
      <p>{t.setup}</p>
    </div>
  );
}
