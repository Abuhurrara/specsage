"use client";

import { ChartColumn, FileText, LogOut, Menu, MessageSquareText, Settings, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useI18n } from "@/i18n/context";
import { request } from "@/lib/api";
import { activeWorkspace, openFresh, useMe } from "@/lib/session";
import type { Me } from "@/lib/types";
import { ChatList } from "./chat-list";
import { LanguageLink } from "./language-link";
import { ErrorNote, IconButton, inputClass, Loading, Logo, Skeleton } from "./ui";

export function AppShell({ children }: { children: ReactNode }) {
  const { lang, t } = useI18n();
  const router = useRouter();
  const pathname = usePathname();
  const { data: me, error, mutate } = useMe();
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    if (me !== null) return;
    const next = pathname + window.location.search;
    router.replace(`/${lang}/login?next=${encodeURIComponent(next)}`);
  }, [me, lang, pathname, router]);

  if (error && !me) {
    return (
      <main id="main" className="mx-auto max-w-lg p-6 pt-24">
        <ErrorNote error={error} onRetry={() => mutate()} />
      </main>
    );
  }
  if (!me) {
    return (
      <Loading>
        <div className="flex h-dvh gap-6 p-4">
          <Skeleton className="hidden w-60 md:block" />
          <Skeleton className="flex-1" />
        </div>
      </Loading>
    );
  }
  return (
    <div className="flex h-dvh flex-col md:flex-row">
      <header className="border-line flex items-center justify-between border-b px-3 py-2 md:hidden">
        <IconButton label={t.menu} aria-expanded={menuOpen} onClick={() => setMenuOpen(true)}>
          <Menu aria-hidden className="size-5" />
        </IconButton>
        <Logo />
        <LanguageLink />
      </header>
      <aside className="bg-plane border-line hidden w-64 shrink-0 border-e md:block">
        <Sidebar me={me} />
      </aside>
      {menuOpen ? <MobileMenu me={me} onClose={() => setMenuOpen(false)} /> : null}
      <main id="main" tabIndex={-1} className="min-h-0 min-w-0 flex-1 overflow-y-auto outline-none">
        {me.workspaces.length ? (
          children
        ) : (
          <div className="mx-auto grid max-w-md grid-cols-1 gap-2 p-6 pt-24">
            <h1 className="text-xl font-semibold">{t.nav.noWorkspace}</h1>
            <p className="text-soft">{t.nav.noWorkspaceText}</p>
          </div>
        )}
      </main>
    </div>
  );
}

function MobileMenu({ me, onClose }: { me: Me; onClose: () => void }) {
  const { t } = useI18n();
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={t.menu}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        const target = event.target as HTMLElement;
        if (target === ref.current || target.closest("a")) onClose();
      }}
      className="bg-plane text-ink fixed inset-y-0 start-0 m-0 h-dvh max-h-none w-72 max-w-[85vw]"
    >
      <IconButton label={t.close} onClick={onClose} className="absolute end-2 top-2.5 z-10">
        <X aria-hidden className="size-5" />
      </IconButton>
      <Sidebar me={me} />
    </dialog>
  );
}

function Sidebar({ me }: { me: Me }) {
  const { lang, t } = useI18n();
  const pathname = usePathname();
  const links = [
    { name: "chat", label: t.nav.chat, icon: MessageSquareText },
    { name: "documents", label: t.nav.documents, icon: FileText },
    { name: "dashboard", label: t.nav.dashboard, icon: ChartColumn },
    { name: "settings", label: t.nav.settings, icon: Settings },
  ];

  async function signOut() {
    await request("/auth/logout", { method: "POST" }).catch(() => {});
    openFresh(`/${lang}/login`);
  }

  return (
    <div className="flex h-full flex-col gap-4 p-3">
      <Link href={`/${lang}`} className="self-start rounded-md px-2 py-1.5">
        <Logo />
      </Link>
      <Workspaces me={me} />
      <nav aria-label={t.nav.label}>
        <ul className="grid grid-cols-1 gap-1">
          {links.map(({ name, label, icon: Icon }) => {
            const href = `/${lang}/app/${name}`;
            const active = pathname === href;
            return (
              <li key={name}>
                <Link
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={`flex min-h-10 items-center gap-3 rounded-md px-3 font-medium ${
                    active ? "bg-ink text-white" : "hover:bg-line/60"
                  }`}
                >
                  <Icon aria-hidden className="size-5" />
                  {label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {me.workspaces.length ? <ChatList /> : null}
      </div>
      <div className="border-line grid grid-cols-1 gap-1 border-t pt-3">
        <p dir="ltr" className="text-soft truncate px-3 text-sm rtl:text-right" title={me.email}>
          {me.email}
        </p>
        <div className="flex items-center justify-between">
          <button
            type="button"
            onClick={signOut}
            className="hover:bg-line/60 flex min-h-10 items-center gap-2 rounded-md px-3 font-medium"
          >
            <LogOut aria-hidden className="size-4 rtl:-scale-x-100" />
            {t.nav.signOut}
          </button>
          <LanguageLink className="hover:bg-line/60" />
        </div>
      </div>
    </div>
  );
}

function Workspaces({ me }: { me: Me }) {
  const { lang, t } = useI18n();
  const [error, setError] = useState<unknown>(null);
  if (me.workspaces.length < 2) {
    return (
      <p dir="auto" className="truncate px-3 font-medium">
        {activeWorkspace(me)?.name}
      </p>
    );
  }
  return (
    <div className="grid grid-cols-1 gap-2 px-1">
      <select
        aria-label={t.nav.workspace}
        value={me.active_workspace_id ?? ""}
        onChange={async (event) => {
          try {
            const body = { workspace_id: event.target.value };
            await request("/me/workspace", { method: "PUT", body });
            openFresh(`/${lang}/app/chat`);
          } catch (reason) {
            setError(reason);
          }
        }}
        className={inputClass}
      >
        {me.workspaces.map((workspace) => (
          <option key={workspace.id} value={workspace.id}>
            {workspace.name}
          </option>
        ))}
      </select>
      <ErrorNote error={error} />
    </div>
  );
}
