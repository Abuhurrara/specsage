"use client";

import { useRouter } from "next/navigation";
import { useState, useSyncExternalStore } from "react";
import { useSWRConfig } from "swr";
import { fill } from "@/i18n/config";
import { useI18n } from "@/i18n/context";
import { request } from "@/lib/api";
import { useMe } from "@/lib/session";
import { AuthForm } from "./auth-form";
import { Button, ErrorNote, Loading, Skeleton } from "./ui";

// The token is in the part after "#", which browsers do not send to servers or write to logs.
function useFragment(): string {
  return useSyncExternalStore(
    (onChange) => {
      window.addEventListener("hashchange", onChange);
      return () => window.removeEventListener("hashchange", onChange);
    },
    () => window.location.hash.slice(1),
    () => "",
  );
}

export function InvitePage() {
  const { lang, t } = useI18n();
  const router = useRouter();
  const token = useFragment();
  const { data: me, isLoading, mutate } = useMe();
  const { mutate: mutateAll } = useSWRConfig();
  const [mode, setMode] = useState<"register" | "login">("register");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function open() {
    // Forget everything that was loaded for the previous workspace.
    await mutateAll(() => true, undefined);
    router.replace(`/${lang}/app/chat`);
  }

  async function accept() {
    setBusy(true);
    setError(null);
    try {
      await request("/invitations/accept", { method: "POST", body: { token } });
      await open();
    } catch (reason) {
      setError(reason);
      setBusy(false);
    }
  }

  if (isLoading) {
    return (
      <Loading>
        <Skeleton className="h-48" />
      </Loading>
    );
  }
  return (
    <>
      <h1 className="mb-3 text-2xl font-semibold">{t.auth.inviteTitle}</h1>
      {!token ? (
        <p className="text-soft">{t.auth.inviteMissing}</p>
      ) : me ? (
        <div className="grid grid-cols-1 gap-5">
          <p className="text-soft break-words">
            {fill(t.auth.inviteSignedIn, { email: me.email })}
          </p>
          <ErrorNote error={error} />
          <Button onClick={accept} disabled={busy}>
            {t.auth.join}
          </Button>
        </div>
      ) : (
        <>
          <p className="text-soft mb-6">{t.auth.inviteText}</p>
          <AuthForm
            mode={mode}
            invitationToken={token}
            onDone={mode === "register" ? open : () => mutate()}
          />
          <p className="mt-6">
            {mode === "register" ? t.auth.haveAccount : t.auth.noAccount}{" "}
            <button
              type="button"
              onClick={() => setMode(mode === "register" ? "login" : "register")}
              className="text-pen font-medium underline"
            >
              {mode === "register" ? t.auth.signIn : t.auth.signUp}
            </button>
          </p>
        </>
      )}
    </>
  );
}
