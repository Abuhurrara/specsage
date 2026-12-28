"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";
import { useI18n } from "@/i18n/context";
import { safeNext, useMe } from "@/lib/session";
import { AuthForm } from "./auth-form";

export function SignInPage({ mode }: { mode: "login" | "register" }) {
  const { lang, t } = useI18n();
  const router = useRouter();
  const query = useSearchParams();
  const { data: me, mutate } = useMe();
  const next = safeNext(query.get("next"), lang);
  const isNew = mode === "register";

  useEffect(() => {
    if (me) router.replace(next);
  }, [me, next, router]);

  const other = isNew ? "login" : "register";
  const suffix = query.get("next") ? `?next=${encodeURIComponent(next)}` : "";
  return (
    <>
      <h1 className="mb-6 text-2xl font-semibold">{isNew ? t.auth.signUp : t.auth.signIn}</h1>
      <AuthForm mode={mode} onDone={() => mutate()} />
      <p className="mt-6">
        {isNew ? t.auth.haveAccount : t.auth.noAccount}{" "}
        <Link href={`/${lang}/${other}${suffix}`} className="text-pen font-medium underline">
          {isNew ? t.auth.signIn : t.auth.signUp}
        </Link>
      </p>
      {isNew ? null : <p className="text-soft mt-3 text-sm">{t.auth.forgot}</p>}
    </>
  );
}
