"use client";

import { ArrowUp, FileText, SearchX, Square, ThumbsDown, ThumbsUp } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { useSWRConfig } from "swr";
import { fill } from "@/i18n/config";
import { useI18n } from "@/i18n/context";
import { copyText, splitCitations, toTurns } from "@/lib/answer";
import { ApiError, get, request } from "@/lib/api";
import { useApi, useRefresh } from "@/lib/session";
import { readEvents } from "@/lib/sse";
import type { Citation, ConversationDetail, DocumentList, Feedback, Message } from "@/lib/types";
import { SetupNotice } from "./setup-notice";
import { SourcePanel } from "./source-panel";
import { ButtonLink, CopyButton, ErrorNote, IconButton, Loading, Skeleton } from "./ui";

type Stage = "searching" | "reading" | "answering";
type OpenSource = { messageId: string; citation: Citation };
type Pending = { question: string; text: string; stage: Stage };

export function ChatPage() {
  return (
    <Suspense>
      <CurrentChat />
    </Suspense>
  );
}

function CurrentChat() {
  const id = useSearchParams().get("c");
  return <Chat key={id ?? "new"} id={id} />;
}

function Chat({ id }: { id: string | null }) {
  const { lang, t } = useI18n();
  const router = useRouter();
  const refresh = useRefresh();
  const { mutate } = useSWRConfig();
  const chat = useApi<ConversationDetail>(id ? `/conversations/${encodeURIComponent(id)}` : null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [announcement, setAnnouncement] = useState("");
  const [source, setSource] = useState<OpenSource | null>(null);
  const controller = useRef<AbortController | null>(null);
  const isOpen = useRef(true);
  const scroller = useRef<HTMLDivElement>(null);
  const followsText = useRef(true);

  const turns = toTurns(chat.data?.messages ?? []);

  useEffect(() => {
    isOpen.current = true;
    return () => {
      isOpen.current = false;
    };
  }, []);

  // Keep the newest text in view, unless the person scrolled up to read something.
  useEffect(() => {
    const element = scroller.current;
    if (element && followsText.current) element.scrollTop = element.scrollHeight;
  }, [turns.length, pending]);

  async function ask(question: string) {
    setError(null);
    setSource(null);
    setPending({ question, text: "", stage: "searching" });
    setAnnouncement(t.chat.stages.searching);
    followsText.current = true;
    controller.current = new AbortController();
    let conversationId = id;
    let isAccepted = false;
    try {
      const response = await request("/ask/stream", {
        method: "POST",
        body: { question, conversation_id: id },
        signal: controller.current.signal,
      });
      isAccepted = true;
      let isDone = false;
      for await (const { event, data } of readEvents(response.body!)) {
        const value = JSON.parse(data);
        if (event === "progress") {
          conversationId = value.conversation_id;
          setPending((now) => now && { ...now, stage: value.stage });
        } else if (event === "delta") {
          setPending((now) => now && { ...now, text: now.text + value.text });
        } else if (event === "error") {
          throw new ApiError(value.code, value.message);
        } else if (event === "done") {
          isDone = true;
          setAnnouncement(value.answer);
        }
      }
      if (!isDone) throw new ApiError("network", "The answer was cut off.");
    } catch (reason) {
      const isStopped = reason instanceof DOMException && reason.name === "AbortError";
      if (!isStopped) setError(reason);
      setAnnouncement("");
      if (!isAccepted) setDraft((now) => now || question);
    }

    // Show what the server stored, so the page always matches the history.
    if (conversationId) {
      const path = `/conversations/${conversationId}`;
      try {
        await mutate(path, get<ConversationDetail>(path), { revalidate: false });
        void refresh("/conversations?");
        if (!id && isOpen.current) {
          router.replace(`/${lang}/app/chat?c=${conversationId}`);
          return;
        }
      } catch (reason) {
        setError(reason);
      }
    }
    setPending(null);
  }

  if (chat.error) {
    return (
      <div className="mx-auto max-w-2xl p-6 pt-16">
        <ErrorNote error={chat.error} onRetry={() => chat.mutate()} />
      </div>
    );
  }
  const isEmpty = !id && !pending;
  return (
    <div className="flex h-full">
      <h1 className="sr-only">{chat.data?.title ?? t.chat.newChat}</h1>
      <section className="flex min-w-0 flex-1 flex-col" aria-label={t.chat.title}>
        <div
          ref={scroller}
          onScroll={({ currentTarget: element }) => {
            const distance = element.scrollHeight - element.scrollTop - element.clientHeight;
            followsText.current = distance < 80;
          }}
          className="min-h-0 flex-1 overflow-y-auto"
        >
          <div className="mx-auto grid max-w-2xl grid-cols-1 gap-10 px-4 py-8 sm:px-6">
            <SetupNotice />
            {isEmpty ? <EmptyChat /> : null}
            {id && !chat.data ? (
              <Loading>
                <div className="grid grid-cols-1 gap-4">
                  <Skeleton className="h-8 w-2/3" />
                  <Skeleton className="h-28" />
                </div>
              </Loading>
            ) : null}
            {turns.map(({ question, answer }) => (
              <article key={question.id} className="grid grid-cols-1 gap-4">
                <Question text={question.content} />
                {answer ? (
                  <Answer
                    message={answer}
                    selected={source?.messageId === answer.id ? source.citation.number : undefined}
                    onSelect={(citation) => setSource({ messageId: answer.id, citation })}
                    onRated={() => chat.mutate()}
                  />
                ) : (
                  <p className="text-soft">
                    {t.chat.failed}{" "}
                    {pending ? null : (
                      <button
                        type="button"
                        onClick={() => ask(question.content)}
                        className="text-pen font-medium underline"
                      >
                        {t.retry}
                      </button>
                    )}
                  </p>
                )}
              </article>
            ))}
            {pending ? (
              <article className="grid grid-cols-1 gap-4" aria-busy>
                <Question text={pending.question} />
                {pending.text ? (
                  <AnswerText text={pending.text} />
                ) : (
                  <p className="text-soft animate-blink">{t.chat.stages[pending.stage]}…</p>
                )}
              </article>
            ) : null}
            <ErrorNote error={error} />
          </div>
        </div>
        <Composer
          draft={draft}
          onDraft={setDraft}
          isBusy={pending !== null}
          onStop={() => controller.current?.abort()}
          onAsk={ask}
        />
        <p className="sr-only" aria-live="polite">
          {announcement}
        </p>
      </section>
      {source ? (
        <SourcePanel
          key={`${source.messageId} ${source.citation.number}`}
          citation={source.citation}
          onClose={() => setSource(null)}
        />
      ) : null}
    </div>
  );
}

function EmptyChat() {
  const { lang, t } = useI18n();
  const { data } = useApi<DocumentList>("/documents?limit=1");
  if (data?.total === 0) {
    return (
      <div className="grid grid-cols-1 justify-items-start gap-3 pt-[12vh]">
        <FileText aria-hidden className="size-8" />
        <h2 className="text-2xl font-semibold">{t.chat.noDocumentsTitle}</h2>
        <p className="text-soft">{t.chat.noDocumentsText}</p>
        <ButtonLink href={`/${lang}/app/documents`} className="mt-2">
          {t.chat.goToDocuments}
        </ButtonLink>
      </div>
    );
  }
  return (
    <div className="grid grid-cols-1 gap-3 pt-[12vh]">
      <h2 className="text-2xl font-semibold sm:text-3xl">{t.chat.emptyTitle}</h2>
      <p>{t.chat.emptyText}</p>
      <p className="text-soft text-sm">{t.chat.privacy}</p>
    </div>
  );
}

function Question({ text }: { text: string }) {
  const { t } = useI18n();
  return (
    <h2 dir="auto" className="text-xl font-semibold break-words whitespace-pre-wrap">
      <span className="sr-only">{t.chat.you}: </span>
      {text}
    </h2>
  );
}

function AnswerText({
  text,
  citations = [],
  selected,
  onSelect,
}: {
  text: string;
  citations?: Citation[];
  selected?: number;
  onSelect?: (citation: Citation) => void;
}) {
  const label = useCitationLabel();
  return (
    <div className="grid grid-cols-1 gap-3 leading-relaxed break-words">
      {text.split(/\n+/).map((line, index) => (
        <p key={index} dir="auto">
          {splitCitations(line).map((part, position) => {
            if ("text" in part) return part.text;
            const citation = citations.find((item) => item.number === part.number);
            const chip =
              "mx-0.5 inline-grid h-6 min-w-6 place-items-center rounded-sm px-1 text-sm font-semibold";
            return citation && onSelect ? (
              <button
                key={position}
                type="button"
                aria-label={label(citation)}
                title={label(citation)}
                aria-pressed={selected === citation.number}
                onClick={() => onSelect(citation)}
                className={`${chip} hover:bg-ink aria-pressed:bg-ink bg-marker hover:text-white aria-pressed:text-white`}
              >
                {part.number}
              </button>
            ) : (
              <span key={position} className={`${chip} bg-marker`}>
                {part.number}
              </span>
            );
          })}
        </p>
      ))}
    </div>
  );
}

function useCitationLabel() {
  const { t } = useI18n();
  return ({ number, document_name, page }: Citation) =>
    fill(page ? t.chat.citationPage : t.chat.citation, {
      n: number,
      name: document_name,
      page: page ?? "",
    });
}

function Answer({
  message,
  selected,
  onSelect,
  onRated,
}: {
  message: Message;
  selected: number | undefined;
  onSelect: (citation: Citation) => void;
  onRated: () => Promise<unknown>;
}) {
  const { t } = useI18n();
  const page = (n: number) => fill(t.chat.page, { page: n });
  return (
    <div className="grid grid-cols-1 gap-4">
      {message.status === "not_found" ? (
        <p
          dir="auto"
          className="border-edge flex items-start gap-3 rounded-md border border-dashed p-4"
        >
          <SearchX aria-hidden className="text-soft mt-0.5 size-5 shrink-0" />
          {message.content}
        </p>
      ) : (
        <AnswerText
          text={message.content}
          citations={message.citations}
          selected={selected}
          onSelect={onSelect}
        />
      )}
      {message.citations.length ? (
        <ul aria-label={t.chat.sources} className="border-line divide-line divide-y border-t">
          {message.citations.map((citation) => (
            <li key={citation.number}>
              <button
                type="button"
                aria-pressed={selected === citation.number}
                onClick={() => onSelect(citation)}
                className="hover:bg-plane aria-pressed:bg-marker-wash flex min-h-11 w-full items-center gap-3 px-2 py-2 text-start"
              >
                <span className="bg-marker grid size-6 shrink-0 place-items-center rounded-sm text-sm font-semibold">
                  {citation.number}
                </span>
                <span className="min-w-0 flex-1 truncate">
                  <bdi>{citation.document_name}</bdi>
                </span>
                <span className="text-soft max-w-[45%] shrink-0 truncate text-sm">
                  {citation.page ? page(citation.page) : citation.section}
                </span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <div className="-ms-2 flex items-center gap-1">
        <CopyButton text={copyText(message.content, message.citations, page)} />
        <Rating message={message} onRated={onRated} />
      </div>
    </div>
  );
}

function Rating({ message, onRated }: { message: Message; onRated: () => Promise<unknown> }) {
  const { t } = useI18n();
  // Shown at once, and replaced by the stored value when that arrives.
  const [choice, setChoice] = useState<Feedback | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const current = isSaving ? choice : message.feedback;

  async function rate(value: Feedback) {
    const feedback = current === value ? null : value;
    setChoice(feedback);
    setIsSaving(true);
    setError(null);
    try {
      await request(`/messages/${message.id}/feedback`, { method: "PUT", body: { feedback } });
      await onRated();
    } catch (reason) {
      setError(reason);
    }
    setIsSaving(false);
  }

  const options = [
    { value: "helpful" as const, label: t.chat.helpful, icon: ThumbsUp },
    { value: "unhelpful" as const, label: t.chat.unhelpful, icon: ThumbsDown },
  ];
  return (
    <>
      {options.map(({ value, label, icon: Icon }) => (
        <IconButton
          key={value}
          label={label}
          aria-pressed={current === value}
          disabled={isSaving}
          onClick={() => rate(value)}
          className="aria-pressed:text-ink"
        >
          <Icon
            aria-hidden
            className="size-[1.15rem]"
            fill={current === value ? "currentColor" : "none"}
          />
        </IconButton>
      ))}
      <ErrorNote error={error} />
    </>
  );
}

function Composer({
  draft,
  onDraft,
  isBusy,
  onAsk,
  onStop,
}: {
  draft: string;
  onDraft: (text: string) => void;
  isBusy: boolean;
  onAsk: (question: string) => void;
  onStop: () => void;
}) {
  const { t } = useI18n();
  const question = draft.trim();

  function submit() {
    if (!question || isBusy) return;
    onDraft("");
    onAsk(question);
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
      className="mx-auto w-full max-w-2xl px-4 pb-4 sm:px-6"
    >
      <div className="border-edge focus-within:border-pen focus-within:outline-pen flex items-end gap-2 rounded-lg border bg-white p-2 focus-within:outline-1">
        <textarea
          aria-label={t.chat.placeholder}
          placeholder={t.chat.placeholder}
          dir="auto"
          rows={1}
          maxLength={2000}
          value={draft}
          onChange={(event) => onDraft(event.target.value)}
          onKeyDown={(event) => {
            // Enter also confirms a word in some input methods. That must not send the question.
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              submit();
            }
          }}
          className="placeholder:text-soft field-sizing-content max-h-40 min-h-10 min-w-0 flex-1 resize-none px-2 py-2 outline-none"
        />
        {/* The keys keep these apart. Sharing one element would turn "stop" into "send" mid-click. */}
        {isBusy ? (
          <button
            key="stop"
            type="button"
            aria-label={t.chat.stop}
            title={t.chat.stop}
            onClick={onStop}
            className="border-edge hover:bg-plane grid size-10 shrink-0 place-items-center rounded-md border"
          >
            <Square aria-hidden className="size-4 fill-current" />
          </button>
        ) : (
          <button
            key="send"
            type="submit"
            aria-label={t.chat.send}
            title={t.chat.send}
            disabled={!question}
            className="bg-ink grid size-10 shrink-0 place-items-center rounded-md text-white disabled:opacity-40"
          >
            <ArrowUp aria-hidden className="size-5" />
          </button>
        )}
      </div>
    </form>
  );
}
