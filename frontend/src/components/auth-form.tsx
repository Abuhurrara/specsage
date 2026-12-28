"use client";

import { Eye, EyeOff } from "lucide-react";
import { useState } from "react";
import { useI18n } from "@/i18n/context";
import { request } from "@/lib/api";
import { Button, ErrorNote, Field } from "./ui";

export function PasswordField({
  label,
  hint,
  name,
  isNew,
}: {
  label: string;
  hint?: string;
  name: string;
  isNew: boolean;
}) {
  const { t } = useI18n();
  const [visible, setVisible] = useState(false);
  const Icon = visible ? EyeOff : Eye;
  return (
    <div className="relative">
      <Field
        label={label}
        hint={hint}
        name={name}
        type={visible ? "text" : "password"}
        autoComplete={isNew ? "new-password" : "current-password"}
        dir="ltr"
        required
        minLength={isNew ? 10 : undefined}
        maxLength={128}
        style={{ paddingInlineEnd: "3rem" }}
      />
      <button
        type="button"
        aria-label={visible ? t.auth.hidePassword : t.auth.showPassword}
        onClick={() => setVisible(!visible)}
        className="text-soft hover:text-ink absolute top-[1.9rem] right-0 grid size-10 place-items-center rounded-md rtl:top-[2.1rem] rtl:right-auto rtl:left-0"
      >
        <Icon aria-hidden className="size-5" />
      </button>
    </div>
  );
}

export function AuthForm({
  mode,
  invitationToken,
  onDone,
}: {
  mode: "login" | "register";
  invitationToken?: string;
  onDone: () => Promise<unknown> | void;
}) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const isNew = mode === "register";

  async function submit(form: FormData) {
    setBusy(true);
    setError(null);
    const body: Record<string, FormDataEntryValue | undefined> = {
      email: String(form.get("email")).trim(),
      password: form.get("password") ?? "",
    };
    if (isNew && invitationToken) body.invitation_token = invitationToken;
    if (isNew && !invitationToken) body.workspace_name = form.get("workspace") ?? "";
    try {
      await request(`/auth/${mode}`, { method: "POST", body });
      await onDone();
    } catch (reason) {
      setError(reason);
      setBusy(false);
    }
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submit(new FormData(event.currentTarget));
      }}
      className="grid grid-cols-1 gap-5"
    >
      <Field
        label={t.auth.email}
        name="email"
        type="email"
        autoComplete="email"
        dir="ltr"
        maxLength={254}
        required
      />
      <PasswordField
        key={mode}
        label={t.auth.password}
        hint={isNew ? t.auth.passwordHint : undefined}
        name="password"
        isNew={isNew}
      />
      {isNew && !invitationToken ? (
        <Field
          label={t.auth.workspaceName}
          hint={t.auth.workspaceHint}
          name="workspace"
          autoComplete="organization"
          dir="auto"
          maxLength={120}
          required
        />
      ) : null}
      <ErrorNote error={error} />
      <Button type="submit" disabled={busy}>
        {isNew ? t.auth.signUp : t.auth.signIn}
      </Button>
    </form>
  );
}
