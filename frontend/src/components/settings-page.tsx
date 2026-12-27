"use client";

import { useState, type ReactNode } from "react";
import { fill, formatDate } from "@/i18n/config";
import { useI18n } from "@/i18n/context";
import { post, request } from "@/lib/api";
import { activeWorkspace, openFresh, useApi, useMe } from "@/lib/session";
import type { ApiKey, Invitation, Me, Member, Role } from "@/lib/types";
import { PasswordField } from "./auth-form";
import {
  Button,
  ConfirmDialog,
  CopyButton,
  ErrorNote,
  Field,
  inputClass,
  Loading,
  Skeleton,
} from "./ui";

export function SettingsPage() {
  const { t } = useI18n();
  const { data: me } = useMe();
  const workspace = me ? activeWorkspace(me) : undefined;
  if (!me || !workspace) return null;
  const isOwner = workspace.role === "owner";
  return (
    <div className="mx-auto grid max-w-3xl grid-cols-1 gap-12 px-4 py-8 sm:px-6">
      <h1 className="text-2xl font-semibold">{t.settings.title}</h1>
      {isOwner ? <WorkspaceName name={workspace.name} /> : null}
      <Members me={me} isOwner={isOwner} />
      {isOwner ? <Invitations /> : null}
      {isOwner ? <ApiKeys /> : null}
      <Password />
    </div>
  );
}

function Section({ title, text, children }: { title: string; text?: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="grid grid-cols-1 gap-4">
      <div>
        <h2 className="text-lg font-semibold">{title}</h2>
        {text ? <p className="text-soft mt-1">{text}</p> : null}
      </div>
      {children}
    </section>
  );
}

/** Runs one action at a time and keeps its error for display. */
function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      return true;
    } catch (reason) {
      setError(reason);
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, run };
}

function List({ children }: { children: ReactNode }) {
  return <ul className="divide-line border-line divide-y border-y">{children}</ul>;
}

function ListSkeleton() {
  return (
    <Loading>
      <Skeleton className="h-16" />
    </Loading>
  );
}

/** A secret that the server shows only once. */
function Secret({ text, value }: { text: string; value: string }) {
  return (
    <div role="status" className="bg-good-wash grid grid-cols-1 gap-2 rounded-md p-4">
      <p className="font-medium">{text}</p>
      <div className="flex items-center gap-2">
        <code dir="ltr" className="min-w-0 flex-1 rounded-sm bg-white px-2 py-2 text-sm break-all">
          {value}
        </code>
        <CopyButton text={value} />
      </div>
    </div>
  );
}

function WorkspaceName({ name }: { name: string }) {
  const { t } = useI18n();
  const { mutate } = useMe();
  const { busy, error, run } = useAction();
  const [isSaved, setIsSaved] = useState(false);
  return (
    <Section title={t.settings.workspace}>
      <form
        className="grid grid-cols-1 gap-3"
        onSubmit={async (event) => {
          event.preventDefault();
          const value = new FormData(event.currentTarget).get("name");
          const done = await run(async () => {
            await request("/workspace", { method: "PATCH", body: { name: value } });
            await mutate();
          });
          setIsSaved(done);
        }}
        onChange={() => setIsSaved(false)}
      >
        <div className="flex items-end gap-3">
          <div className="flex-1">
            <Field
              label={t.auth.workspaceName}
              name="name"
              defaultValue={name}
              dir="auto"
              maxLength={120}
              required
            />
          </div>
          <Button type="submit" variant="secondary" disabled={busy}>
            <span aria-live="polite">{isSaved ? t.saved : t.save}</span>
          </Button>
        </div>
        <ErrorNote error={error} />
      </form>
    </Section>
  );
}

function Members({ me, isOwner }: { me: Me; isOwner: boolean }) {
  const { lang, t } = useI18n();
  const { mutate: reloadMe } = useMe();
  const { data, error, mutate } = useApi<Member[]>("/workspace/members");
  const { error: actionError, run } = useAction();
  const [removing, setRemoving] = useState<Member | null>(null);
  const isLeaving = removing?.user_id === me.id;
  return (
    <Section title={t.settings.members}>
      <ErrorNote error={error ?? actionError} />
      {data ? (
        <List>
          {data.map((member) => (
            <li key={member.user_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
              <p className="flex min-w-0 flex-1 basis-48 gap-1">
                <bdi className="truncate">{member.email}</bdi>
                {member.user_id === me.id ? (
                  <span className="text-soft shrink-0">({t.settings.you})</span>
                ) : null}
              </p>
              {isOwner ? (
                <select
                  aria-label={fill(t.settings.role, { email: member.email })}
                  value={member.role}
                  onChange={async (event) => {
                    const role = event.target.value as Role;
                    await run(() =>
                      request(`/workspace/members/${member.user_id}`, {
                        method: "PATCH",
                        body: { role },
                      }),
                    );
                    await Promise.all([mutate(), member.user_id === me.id ? reloadMe() : null]);
                  }}
                  className={`${inputClass} w-auto!`}
                >
                  <option value="owner">{t.settings.owner}</option>
                  <option value="member">{t.settings.member}</option>
                </select>
              ) : (
                <span className="text-soft">{t.settings[member.role]}</span>
              )}
              {isOwner || member.user_id === me.id ? (
                <Button variant="quiet" onClick={() => setRemoving(member)} className="text-bad">
                  {member.user_id === me.id ? t.settings.leave : t.settings.remove}
                </Button>
              ) : null}
            </li>
          ))}
        </List>
      ) : error ? null : (
        <ListSkeleton />
      )}
      {removing ? (
        <ConfirmDialog
          title={
            isLeaving
              ? t.settings.leaveTitle
              : fill(t.settings.removeTitle, { email: removing.email })
          }
          text={isLeaving ? t.settings.leaveText : t.settings.removeText}
          action={isLeaving ? t.settings.leave : t.settings.remove}
          onClose={() => setRemoving(null)}
          onConfirm={async () => {
            await request(`/workspace/members/${removing.user_id}`, { method: "DELETE" });
            if (isLeaving) openFresh(`/${lang}/app/chat`);
            else await mutate();
          }}
        />
      ) : null}
    </Section>
  );
}

function Invitations() {
  const { lang, t } = useI18n();
  const { data, error, mutate } = useApi<Invitation[]>("/workspace/invitations");
  const { busy, error: actionError, run } = useAction();
  const [role, setRole] = useState<Role>("member");
  const [link, setLink] = useState<string | null>(null);

  const create = () =>
    run(async () => {
      const { token } = await post<{ token: string }>("/workspace/invitations", { role });
      setLink(`${window.location.origin}/${lang}/invite#${token}`);
      await mutate();
    });

  return (
    <Section title={t.settings.invitations} text={t.settings.invitationsText}>
      <div className="flex flex-wrap gap-3">
        <select
          aria-label={t.settings.invitations}
          value={role}
          onChange={(event) => setRole(event.target.value as Role)}
          className={`${inputClass} w-auto!`}
        >
          <option value="member">{t.settings.member}</option>
          <option value="owner">{t.settings.owner}</option>
        </select>
        <Button variant="secondary" onClick={create} disabled={busy}>
          {t.settings.createInvitation}
        </Button>
      </div>
      <ErrorNote error={error ?? actionError} />
      {link ? <Secret key={link} text={t.settings.invitationReady} value={link} /> : null}
      {!data ? (
        error ? null : (
          <ListSkeleton />
        )
      ) : data.length ? (
        <List>
          {data.map((invitation) => (
            <li key={invitation.id} className="flex items-center justify-between gap-4 py-2">
              <p>
                {t.settings[invitation.role]}{" "}
                <span className="text-soft">
                  · {fill(t.settings.expires, { date: formatDate(lang, invitation.expires_at) })}
                </span>
              </p>
              <Button
                variant="quiet"
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    const path = `/workspace/invitations/${invitation.id}`;
                    await request(path, { method: "DELETE" });
                    setLink(null);
                    await mutate();
                  })
                }
              >
                {t.settings.revoke}
              </Button>
            </li>
          ))}
        </List>
      ) : (
        <p className="text-soft">{t.settings.noInvitations}</p>
      )}
    </Section>
  );
}

function ApiKeys() {
  const { lang, t } = useI18n();
  const { data, error, mutate } = useApi<ApiKey[]>("/workspace/api-keys");
  const { busy, error: actionError, run } = useAction();
  const [secret, setSecret] = useState<string | null>(null);
  const [revoking, setRevoking] = useState<ApiKey | null>(null);
  return (
    <Section title={t.settings.keys} text={t.settings.keysText}>
      <form
        className="flex items-end gap-3"
        onSubmit={async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const name = new FormData(form).get("name");
          const done = await run(async () => {
            const { key } = await post<{ key: string }>("/workspace/api-keys", { name });
            setSecret(key);
            await mutate();
          });
          if (done) form.reset();
        }}
      >
        <div className="flex-1">
          <Field label={t.settings.keyName} name="name" dir="auto" maxLength={80} required />
        </div>
        <Button type="submit" variant="secondary" disabled={busy}>
          {t.settings.createKey}
        </Button>
      </form>
      <ErrorNote error={error ?? actionError} />
      {secret ? <Secret key={secret} text={t.settings.keyReady} value={secret} /> : null}
      {!data ? (
        error ? null : (
          <ListSkeleton />
        )
      ) : data.length ? (
        <List>
          {data.map((key) => (
            <li key={key.id} className="flex min-h-14 items-center justify-between gap-4 py-2">
              <div className="min-w-0">
                <p dir="auto" className="truncate font-medium">
                  {key.name}
                </p>
                <p className="text-soft text-sm">
                  <code dir="ltr">{key.prefix}…</code> ·{" "}
                  {key.last_used_at
                    ? fill(t.settings.keyUsed, { date: formatDate(lang, key.last_used_at) })
                    : t.settings.keyUnused}
                </p>
              </div>
              {key.revoked_at ? (
                <span className="text-soft px-4">{t.settings.keyRevoked}</span>
              ) : (
                <Button
                  variant="quiet"
                  aria-label={`${t.settings.revoke}: ${key.name}`}
                  onClick={() => setRevoking(key)}
                  className="text-bad"
                >
                  {t.settings.revoke}
                </Button>
              )}
            </li>
          ))}
        </List>
      ) : (
        <p className="text-soft">{t.settings.noKeys}</p>
      )}
      {revoking ? (
        <ConfirmDialog
          title={fill(t.settings.revokeTitle, { name: revoking.name })}
          text={t.settings.revokeText}
          action={t.settings.revoke}
          onClose={() => setRevoking(null)}
          onConfirm={async () => {
            await request(`/workspace/api-keys/${revoking.id}`, { method: "DELETE" });
            setSecret(null);
            await mutate();
          }}
        />
      ) : null}
    </Section>
  );
}

function Password() {
  const { t } = useI18n();
  const { mutate } = useMe();
  const { busy, error, run } = useAction();
  const [isDone, setIsDone] = useState(false);
  return (
    <Section title={t.settings.password}>
      <form
        className="grid max-w-md grid-cols-1 gap-4"
        onSubmit={async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const data = new FormData(form);
          setIsDone(false);
          const done = await run(async () => {
            const body = { current_password: data.get("current"), new_password: data.get("new") };
            await request("/auth/password", { method: "POST", body });
            await mutate(); // the new session has a new CSRF token
          });
          setIsDone(done);
          if (done) form.reset();
        }}
      >
        <PasswordField label={t.settings.currentPassword} name="current" isNew={false} />
        <PasswordField label={t.settings.newPassword} hint={t.auth.passwordHint} name="new" isNew />
        <ErrorNote error={error} />
        {isDone ? (
          <p role="status" className="text-good font-medium">
            {t.settings.passwordChanged}
          </p>
        ) : null}
        <div>
          <Button type="submit" variant="secondary" disabled={busy}>
            {t.settings.changePassword}
          </Button>
        </div>
      </form>
    </Section>
  );
}
