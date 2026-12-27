"use client";

import { useState } from "react";
import { count, fill, formatDate, locale } from "@/i18n/config";
import { useI18n } from "@/i18n/context";
import { useApi } from "@/lib/session";
import type { Usage } from "@/lib/types";
import { ErrorNote, Loading, Skeleton } from "./ui";
import { UsageChart } from "./usage-chart";

const PERIODS = [7, 30, 90];

export function DashboardPage() {
  const { lang, t } = useI18n();
  const [days, setDays] = useState(30);
  const { data, error, isValidating, mutate } = useApi<Usage>(`/usage?days=${days}`, {
    keepPreviousData: true,
  });
  return (
    <div className="mx-auto grid max-w-4xl grid-cols-1 gap-8 px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t.dashboard.title}</h1>
        <div
          role="group"
          aria-label={t.dashboard.period}
          className="border-edge flex overflow-hidden rounded-md border"
        >
          {PERIODS.map((period) => (
            <button
              key={period}
              type="button"
              aria-pressed={period === days}
              onClick={() => setDays(period)}
              className="aria-pressed:bg-ink hover:bg-plane min-h-10 px-3 text-sm font-medium -outline-offset-2 aria-pressed:text-white"
            >
              {count(lang, t.dashboard.last, period)}
            </button>
          ))}
        </div>
      </div>
      <ErrorNote error={error} onRetry={() => mutate()} />
      {data ? (
        <div
          aria-busy={isValidating}
          className={`grid gap-10 transition-opacity ${isValidating && data.days.length !== days ? "opacity-60" : ""}`}
        >
          <Tiles usage={data} />
          <UsageChart usage={data} />
          <Unanswered items={data.unanswered} hasQuestions={data.questions > 0} />
        </div>
      ) : error ? null : (
        <Loading>
          <div className="grid grid-cols-1 gap-10">
            <Skeleton className="h-28" />
            <Skeleton className="h-64" />
          </div>
        </Loading>
      )}
    </div>
  );
}

function Tiles({ usage }: { usage: Usage }) {
  const { lang, t } = useI18n();
  const number = new Intl.NumberFormat(locale(lang));
  const seconds = new Intl.NumberFormat(locale(lang), { maximumSignificantDigits: 2 });
  const percent = new Intl.NumberFormat(locale(lang), { style: "percent" });
  const ratings = usage.helpful + usage.unhelpful;
  const tiles = [
    { label: t.dashboard.questions, value: number.format(usage.questions) },
    {
      label: t.dashboard.answered,
      value: usage.questions ? percent.format(usage.answered / usage.questions) : "–",
    },
    {
      label: t.dashboard.responseTime,
      value:
        usage.median_response_ms === null
          ? "–"
          : fill(t.dashboard.seconds, { n: seconds.format(usage.median_response_ms / 1000) }),
      note: usage.median_response_ms === null ? undefined : t.dashboard.responseHint,
    },
    {
      label: t.dashboard.feedback,
      value: ratings
        ? fill(t.dashboard.feedbackValue, {
            helpful: number.format(usage.helpful),
            total: number.format(ratings),
          })
        : "–",
      note: ratings ? undefined : t.dashboard.noRatings,
    },
    {
      label: t.dashboard.documents,
      value: number.format(usage.documents),
      note: !usage.documents
        ? undefined
        : usage.documents === usage.documents_ready
          ? t.dashboard.allReady
          : fill(t.dashboard.someReady, { n: number.format(usage.documents_ready) }),
    },
  ];
  return (
    <dl className="border-line grid grid-cols-2 gap-x-6 gap-y-6 border-y py-6 sm:grid-cols-3 lg:grid-cols-5">
      {tiles.map(({ label, value, note }) => (
        <div key={label} className="flex flex-col">
          <dt className="text-soft text-sm">{label}</dt>
          <dd className="mt-1 text-3xl font-semibold">{value}</dd>
          {note ? <dd className="text-soft mt-1 text-sm">{note}</dd> : null}
        </div>
      ))}
    </dl>
  );
}

function Unanswered({
  items,
  hasQuestions,
}: {
  items: Usage["unanswered"];
  hasQuestions: boolean;
}) {
  const { lang, t } = useI18n();
  if (!hasQuestions) return null;
  return (
    <section aria-labelledby="unanswered" className="grid grid-cols-1 gap-3">
      <h2 id="unanswered" className="text-lg font-semibold">
        {t.dashboard.unansweredTitle}
      </h2>
      {items === null ? (
        <p className="text-soft">{t.dashboard.unansweredOwners}</p>
      ) : items.length ? (
        <>
          <p className="text-soft">{t.dashboard.unansweredText}</p>
          <ul className="divide-line border-line divide-y border-y">
            {items.map(({ question, asked_at }) => (
              <li key={asked_at} className="flex flex-wrap justify-between gap-x-6 gap-y-1 py-3">
                <p dir="auto" className="min-w-0 flex-1 basis-64 break-words">
                  {question}
                </p>
                <time dateTime={asked_at} className="text-soft text-sm">
                  {formatDate(lang, asked_at)}
                </time>
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p className="text-soft">{t.dashboard.unansweredEmpty}</p>
      )}
    </section>
  );
}
