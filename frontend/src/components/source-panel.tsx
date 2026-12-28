"use client";

import { ExternalLink, X } from "lucide-react";
import { useEffect, useRef, useSyncExternalStore } from "react";
import { fill } from "@/i18n/config";
import { useI18n } from "@/i18n/context";
import { useApi } from "@/lib/session";
import type { Citation, Passage } from "@/lib/types";
import { Dialog, ErrorNote, IconButton, Loading, Skeleton } from "./ui";

const WIDE = "(min-width: 64rem)";

function useIsWide() {
  return useSyncExternalStore(
    (onChange) => {
      const query = window.matchMedia(WIDE);
      query.addEventListener("change", onChange);
      return () => query.removeEventListener("change", onChange);
    },
    () => window.matchMedia(WIDE).matches,
    () => true,
  );
}

/** The passage behind a citation: beside the chat on wide screens, on top of it on small ones. */
export function SourcePanel({ citation, onClose }: { citation: Citation; onClose: () => void }) {
  const { t } = useI18n();
  if (useIsWide()) return <SidePanel citation={citation} onClose={onClose} />;
  return (
    <Dialog
      title={t.chat.sourceTitle}
      onClose={onClose}
      className="mt-auto mb-0 max-h-[85dvh] w-full max-w-none rounded-t-lg p-5 sm:mx-auto sm:max-w-2xl"
    >
      <Source citation={citation} />
    </Dialog>
  );
}

function SidePanel({ citation, onClose }: { citation: Citation; onClose: () => void }) {
  const { t } = useI18n();
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    // Take keyboard users to the source, and back to the citation when it closes.
    const opener = document.activeElement;
    heading.current?.focus();
    return () => {
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);
  return (
    <aside
      aria-labelledby="source-title"
      onKeyDown={(event) => {
        if (event.key === "Escape") onClose();
      }}
      className="bg-plane border-line w-[26rem] shrink-0 overflow-y-auto border-s p-5"
    >
      <div className="mb-3 flex items-center justify-between">
        <h2
          ref={heading}
          tabIndex={-1}
          id="source-title"
          className="text-lg font-semibold outline-none"
        >
          {t.chat.sourceTitle}
        </h2>
        <IconButton label={t.close} onClick={onClose} className="hover:bg-line -me-2">
          <X aria-hidden className="size-5" />
        </IconButton>
      </div>
      <Source citation={citation} />
    </aside>
  );
}

function Source({ citation }: { citation: Citation }) {
  const { t } = useI18n();
  const isDeleted = !citation.document_id || !citation.chunk_id;
  const { data, error, mutate } = useApi<Passage>(
    isDeleted ? null : `/documents/${citation.document_id}/passages/${citation.chunk_id}`,
  );
  const isPdf = citation.document_name.toLowerCase().endsWith(".pdf");
  const file = `/api/v1/documents/${citation.document_id}/file`;
  return (
    <div className="grid grid-cols-1 gap-4">
      <div className="border-line rounded-md border bg-white">
        <div className="border-line flex items-start justify-between gap-3 border-b">
          <div className="min-w-0 px-4 py-3">
            <p dir="auto" className="font-medium break-words">
              {citation.document_name}
            </p>
            {citation.section ? (
              <p dir="auto" className="text-soft text-sm break-words">
                {citation.section}
              </p>
            ) : null}
          </div>
          <p className="bg-marker me-4 shrink-0 rounded-b-sm px-3 pt-4 pb-2 text-sm font-semibold">
            {citation.page ? fill(t.chat.page, { page: citation.page }) : t.chat.noPage}
          </p>
        </div>
        <div className="p-4">
          {isDeleted ? (
            <p className="text-soft">{t.chat.sourceDeleted}</p>
          ) : error ? (
            <ErrorNote error={error} onRetry={() => mutate()} />
          ) : data ? (
            <blockquote dir="auto" className="leading-loose break-words whitespace-pre-wrap">
              <mark className="highlight">{data.content}</mark>
            </blockquote>
          ) : (
            <Loading>
              <Skeleton className="h-40" />
            </Loading>
          )}
        </div>
      </div>
      {isDeleted ? null : (
        <a
          href={isPdf && citation.page ? `${file}#page=${citation.page}` : file}
          target={isPdf ? "_blank" : undefined}
          rel="noreferrer"
          className="text-pen inline-flex min-h-10 items-center gap-2 justify-self-start font-medium underline"
        >
          {isPdf && citation.page
            ? fill(t.chat.openPage, { page: citation.page })
            : t.chat.openFile}
          <ExternalLink aria-hidden className="size-4 rtl:-scale-x-100" />
        </a>
      )}
    </div>
  );
}
