"use client";

import { Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useI18n } from "@/i18n/context";
import { request } from "@/lib/api";
import { useApi, useRefresh } from "@/lib/session";
import type { Conversation } from "@/lib/types";
import { Button, ConfirmDialog, IconButton, Loading, Skeleton } from "./ui";

const PAGE_SIZE = 50;

export function ChatList() {
  return (
    <Suspense>
      <Chats />
    </Suspense>
  );
}

function Chats() {
  const { lang, t } = useI18n();
  const [pages, setPages] = useState(1);
  return (
    <section aria-labelledby="chat-list" className="grid grid-cols-1 gap-1">
      <div className="flex items-center justify-between ps-3">
        <h2 id="chat-list" className="text-soft text-sm font-medium">
          {t.chat.history}
        </h2>
        <Link
          href={`/${lang}/app/chat`}
          aria-label={t.chat.newChat}
          title={t.chat.newChat}
          className="hover:bg-line/60 grid size-10 place-items-center rounded-md"
        >
          <Plus aria-hidden className="size-5" />
        </Link>
      </div>
      {Array.from({ length: pages }, (_, page) => (
        <ChatListPage
          key={page}
          page={page}
          onMore={page === pages - 1 ? () => setPages(pages + 1) : undefined}
        />
      ))}
    </section>
  );
}

function ChatListPage({ page, onMore }: { page: number; onMore?: () => void }) {
  const { lang, t } = useI18n();
  const router = useRouter();
  const pathname = usePathname();
  const current = useSearchParams().get("c");
  const refresh = useRefresh();
  const { data: chats } = useApi<Conversation[]>(
    `/conversations?limit=${PAGE_SIZE}&offset=${page * PAGE_SIZE}`,
  );
  const [deleting, setDeleting] = useState<Conversation | null>(null);
  const chatPath = `/${lang}/app/chat`;

  if (!chats) {
    return (
      <Loading>
        <Skeleton className="mx-3 h-24" />
      </Loading>
    );
  }
  if (!chats.length && page === 0) {
    return <p className="text-soft px-3 text-sm">{t.chat.noHistory}</p>;
  }
  return (
    <>
      <ul>
        {chats.map((chat) => {
          const active = pathname === chatPath && chat.id === current;
          return (
            <li
              key={chat.id}
              className={`group flex items-center rounded-md ${active ? "bg-line" : "hover:bg-line/60"}`}
            >
              <Link
                href={`${chatPath}?c=${chat.id}`}
                dir="auto"
                aria-current={active ? "page" : undefined}
                className="min-w-0 flex-1 truncate rounded-md px-3 py-2 text-sm"
              >
                {chat.title}
              </Link>
              <IconButton
                label={`${t.chat.deleteChat}: ${chat.title}`}
                onClick={() => setDeleting(chat)}
                className="hover:bg-line focus-visible:opacity-100 md:opacity-0 md:group-focus-within:opacity-100 md:group-hover:opacity-100"
              >
                <Trash2 aria-hidden className="size-4" />
              </IconButton>
            </li>
          );
        })}
      </ul>
      {onMore && chats.length === PAGE_SIZE ? (
        <Button variant="quiet" onClick={onMore} className="text-sm">
          {t.loadMore}
        </Button>
      ) : null}
      {deleting ? (
        <ConfirmDialog
          title={t.chat.deleteChat}
          text={t.chat.deleteChatText}
          action={t.chat.deleteChat}
          onClose={() => setDeleting(null)}
          onConfirm={async () => {
            await request(`/conversations/${deleting.id}`, { method: "DELETE" });
            if (deleting.id === current) router.replace(chatPath);
            await refresh("/conversations?");
          }}
        />
      ) : null}
    </>
  );
}
