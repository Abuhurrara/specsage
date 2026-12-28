"use client";

import { CircleCheck, CircleX, Clock, LoaderCircle, Trash2, Upload, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { count, fill, formatDate, locale } from "@/i18n/config";
import { useI18n } from "@/i18n/context";
import { ApiError, request } from "@/lib/api";
import { useErrorText } from "@/lib/errors";
import { useApi, useMe, useRefresh } from "@/lib/session";
import type { DocumentItem, DocumentList } from "@/lib/types";
import { SetupNotice } from "./setup-notice";
import { Button, ConfirmDialog, ErrorNote, IconButton, Loading, Skeleton } from "./ui";

const PAGE_SIZE = 50;
const POLL_MS = 2000;

export function DocumentsPage() {
  const { t } = useI18n();
  const [pages, setPages] = useState(1);
  return (
    <div className="mx-auto grid max-w-4xl grid-cols-1 gap-6 px-4 py-8 sm:px-6">
      <h1 className="text-2xl font-semibold">{t.documents.title}</h1>
      <SetupNotice />
      <Uploader />
      <section aria-label={t.documents.list} className="grid grid-cols-1 gap-3">
        {Array.from({ length: pages }, (_, page) => (
          <DocumentPage
            key={page}
            page={page}
            onMore={page === pages - 1 ? () => setPages(pages + 1) : undefined}
          />
        ))}
      </section>
    </div>
  );
}

type UploadState = { id: number; name: string; error: unknown };
let nextUpload = 0;

function Uploader() {
  const { t } = useI18n();
  const errorText = useErrorText();
  const refresh = useRefresh();
  const limit = useMe().data?.max_upload_mb ?? 0;
  const input = useRef<HTMLInputElement>(null);
  const [isOver, setIsOver] = useState(false);
  const [uploads, setUploads] = useState<UploadState[]>([]);

  // A file dropped next to the box would otherwise replace the page.
  useEffect(() => {
    const prevent = (event: DragEvent) => event.preventDefault();
    window.addEventListener("dragover", prevent);
    window.addEventListener("drop", prevent);
    return () => {
      window.removeEventListener("dragover", prevent);
      window.removeEventListener("drop", prevent);
    };
  }, []);

  const dismiss = (id: number) => setUploads((now) => now.filter((item) => item.id !== id));

  async function uploadOne(file: File) {
    if (!/\.(pdf|docx|txt)$/i.test(file.name)) throw new ApiError("unsupported_file_type", "");
    if (limit && file.size > limit * 1024 * 1024) throw new ApiError("file_too_large", "");
    const body = new FormData();
    body.append("file", file);
    await request("/documents", { method: "POST", body });
  }

  async function upload(files: File[]) {
    const queue = files.map((file) => ({ file, id: nextUpload++ }));
    setUploads((now) => [
      ...now,
      ...queue.map(({ file, id }) => ({ id, name: file.name, error: null })),
    ]);
    // One after another, so a slow connection finishes the first file sooner.
    for (const { file, id } of queue) {
      try {
        await uploadOne(file);
        await refresh("/documents?");
        dismiss(id);
      } catch (error) {
        setUploads((now) => now.map((item) => (item.id === id ? { ...item, error } : item)));
      }
    }
  }

  return (
    <div className="grid grid-cols-1 gap-3">
      <div
        onDragOver={() => setIsOver(true)}
        onDragLeave={() => setIsOver(false)}
        onDrop={(event) => {
          setIsOver(false);
          void upload([...event.dataTransfer.files]);
        }}
        className={`rounded-lg border-2 border-dashed px-4 py-8 text-center ${
          isOver ? "border-pen bg-pen-wash" : "border-edge"
        }`}
      >
        <Upload aria-hidden className="text-soft mx-auto mb-3 size-6" />
        <p>
          {isOver ? (
            t.documents.dropNow
          ) : (
            <>
              {t.documents.drop}{" "}
              <button
                type="button"
                onClick={() => input.current?.click()}
                className="text-pen font-medium underline"
              >
                {t.documents.choose}
              </button>
            </>
          )}
        </p>
        {limit ? (
          <p className="text-soft mt-1 text-sm">{fill(t.documents.formats, { mb: limit })}</p>
        ) : null}
        <input
          ref={input}
          type="file"
          multiple
          hidden
          accept=".pdf,.docx,.txt"
          onChange={(event) => {
            void upload([...(event.target.files ?? [])]);
            event.target.value = "";
          }}
        />
      </div>
      <ul aria-live="polite" className="grid grid-cols-1 gap-2 empty:hidden">
        {uploads.map(({ id, name, error }) => (
          <li
            key={id}
            className={`flex items-center gap-3 rounded-md px-4 py-2 ${error ? "bg-bad-wash" : "bg-plane"}`}
          >
            {error ? (
              <CircleX aria-hidden className="text-bad size-5 shrink-0" />
            ) : (
              <LoaderCircle aria-hidden className="size-5 shrink-0 animate-spin" />
            )}
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">
                <bdi>{name}</bdi>
              </p>
              <p className={`text-sm ${error ? "text-bad" : "text-soft"}`}>
                {error ? errorText(error) : t.documents.uploading}
              </p>
            </div>
            {error ? (
              <IconButton
                label={`${t.documents.dismiss}: ${name}`}
                onClick={() => dismiss(id)}
                className="hover:bg-white"
              >
                <X aria-hidden className="size-4" />
              </IconButton>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

const isBusy = (item: DocumentItem) => item.status === "queued" || item.status === "processing";

function DocumentPage({ page, onMore }: { page: number; onMore?: () => void }) {
  const { lang, t } = useI18n();
  const refresh = useRefresh();
  const [deleting, setDeleting] = useState<DocumentItem | null>(null);
  const { data, error, mutate } = useApi<DocumentList>(
    `/documents?limit=${PAGE_SIZE}&offset=${page * PAGE_SIZE}`,
    { refreshInterval: (latest) => (latest?.items.some(isBusy) ? POLL_MS : 0) },
  );

  if (error && !data) return <ErrorNote error={error} onRetry={() => mutate()} />;
  if (!data) {
    return (
      <Loading>
        <div className="grid grid-cols-1 gap-2">
          <Skeleton className="h-16" />
          <Skeleton className="h-16" />
          <Skeleton className="h-16" />
        </div>
      </Loading>
    );
  }
  if (!data.total) {
    return page ? null : (
      <div className="py-10 text-center">
        <h2 className="text-lg font-semibold">{t.documents.emptyTitle}</h2>
        <p className="text-soft mx-auto mt-1 max-w-md">{t.documents.emptyText}</p>
      </div>
    );
  }
  return (
    <>
      {page === 0 ? (
        <p className="text-soft text-sm">{count(lang, t.documents.total, data.total)}</p>
      ) : null}
      <ul className="divide-line border-line divide-y border-y">
        {data.items.map((item) => (
          <DocumentRow key={item.id} item={item} onDelete={() => setDeleting(item)} />
        ))}
      </ul>
      {onMore && data.total > (page + 1) * PAGE_SIZE ? (
        <Button variant="secondary" onClick={onMore} className="justify-self-center">
          {t.loadMore}
        </Button>
      ) : null}
      {deleting ? (
        <ConfirmDialog
          title={t.documents.deleteTitle}
          text={fill(t.documents.deleteText, { name: deleting.name })}
          action={t.documents.deleteAction}
          onClose={() => setDeleting(null)}
          onConfirm={async () => {
            await request(`/documents/${deleting.id}`, { method: "DELETE" });
            await refresh("/documents?");
          }}
        />
      ) : null}
    </>
  );
}

function DocumentRow({ item, onDelete }: { item: DocumentItem; onDelete: () => void }) {
  const { lang, t } = useI18n();
  const errorText = useErrorText();
  const size = new Intl.NumberFormat(locale(lang), {
    style: "unit",
    unit: item.size_bytes < 1024 * 1024 ? "kilobyte" : "megabyte",
    maximumFractionDigits: item.size_bytes < 1024 * 1024 ? 0 : 1,
  }).format(Math.max(1, item.size_bytes / 1024) / (item.size_bytes < 1024 * 1024 ? 1 : 1024));
  const details = [
    item.page_count ? count(lang, t.documents.pages, item.page_count) : null,
    size,
    formatDate(lang, item.created_at),
  ].filter(Boolean);
  return (
    <li className="flex items-center gap-3 py-3">
      <div className="min-w-0 flex-1">
        <a
          href={`/api/v1/documents/${item.id}/file`}
          target={item.file_type === "pdf" ? "_blank" : undefined}
          rel="noreferrer"
          aria-label={fill(t.documents.open, { name: item.name })}
          className="block truncate font-medium hover:underline"
        >
          <bdi>{item.name}</bdi>
        </a>
        <p className="text-soft text-sm">{details.join(" · ")}</p>
        {item.status === "failed" ? (
          <p className="text-bad mt-1 text-sm">
            {errorText(new ApiError(item.error_code ?? "processing_failed", ""))}
          </p>
        ) : isBusy(item) && item.error_code ? (
          <p className="mt-1 text-sm">{t.documents.waiting}</p>
        ) : null}
      </div>
      <Status status={item.status} />
      {item.can_delete ? (
        <IconButton label={fill(t.documents.delete, { name: item.name })} onClick={onDelete}>
          <Trash2 aria-hidden className="size-[1.15rem]" />
        </IconButton>
      ) : (
        <span className="w-10" />
      )}
    </li>
  );
}

const statusLooks = {
  queued: { icon: Clock, className: "text-soft" },
  processing: { icon: LoaderCircle, className: "text-pen [&>svg]:animate-spin" },
  ready: { icon: CircleCheck, className: "text-good" },
  failed: { icon: CircleX, className: "text-bad" },
};

function Status({ status }: { status: DocumentItem["status"] }) {
  const { t } = useI18n();
  const { icon: Icon, className } = statusLooks[status];
  return (
    <p role="status" className={`flex items-center gap-1.5 text-sm font-medium ${className}`}>
      <Icon aria-hidden className="size-4" />
      {t.documents.status[status]}
    </p>
  );
}
