"use client";

import { useState } from "react";
import { locale } from "@/i18n/config";
import { useI18n } from "@/i18n/context";
import { ticks } from "@/lib/scale";
import type { Usage, UsageDay } from "@/lib/types";

const total = (day: UsageDay) => day.answered + day.not_found + day.failed;

/** Questions per day as stacked columns. In Arabic, time runs from right to left. */
export function UsageChart({ usage }: { usage: Usage }) {
  const { lang, t } = useI18n();
  const [active, setActive] = useState<number | null>(null);
  const { days } = usage;
  const number = new Intl.NumberFormat(locale(lang));
  const short = new Intl.DateTimeFormat(locale(lang), {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
  // Stacked from the baseline up.
  const series = [
    { key: "answered", label: t.dashboard.answered, color: "bg-series-answered" },
    { key: "not_found", label: t.dashboard.notFound, color: "bg-series-missing" },
    { key: "failed", label: t.dashboard.failed, color: "bg-series-failed" },
  ] as const;

  if (!usage.questions) {
    return (
      <section className="bg-plane rounded-lg px-4 py-14 text-center">
        <h2 className="text-lg font-semibold">{t.dashboard.noQuestions}</h2>
        <p className="text-soft mt-1">{t.dashboard.noQuestionsText}</p>
      </section>
    );
  }

  const values = ticks(Math.max(...days.map(total)));
  const top = values.at(-1) ?? 1;
  const labelEvery = Math.ceil(days.length / 6);
  const current = active === null ? undefined : days[active];
  const describe = (day: UsageDay) =>
    [
      short.format(new Date(day.day)),
      ...series.map(({ key, label }) => `${label}: ${number.format(day[key])}`),
    ].join(", ");

  function move(event: React.KeyboardEvent) {
    const forward = lang === "ar" ? "ArrowLeft" : "ArrowRight";
    const back = lang === "ar" ? "ArrowRight" : "ArrowLeft";
    const from = active ?? days.length - 1;
    const next = { [forward]: from + 1, [back]: from - 1, Home: 0, End: days.length - 1 }[
      event.key
    ];
    if (next === undefined) return;
    event.preventDefault();
    setActive(Math.min(days.length - 1, Math.max(0, next)));
  }

  return (
    <section aria-labelledby="chart" className="grid grid-cols-1 gap-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <h2 id="chart" className="text-lg font-semibold">
          {t.dashboard.chartTitle}
        </h2>
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {series.map(({ key, label, color }) => (
            <li key={key} className="flex items-center gap-1.5">
              <span aria-hidden className={`size-3 rounded-[3px] ${color}`} />
              {label}
            </li>
          ))}
        </ul>
      </div>
      <div className="flex gap-2">
        <div aria-hidden className="text-soft relative h-52 w-7 text-end text-xs tabular-nums">
          {values.map((value) => (
            <span
              key={value}
              className="absolute end-0 -translate-y-1/2 leading-none"
              style={{ top: `${100 - (value / top) * 100}%` }}
            >
              {number.format(value)}
            </span>
          ))}
        </div>
        <div className="min-w-0 flex-1">
          <div
            role="group"
            tabIndex={0}
            aria-label={t.dashboard.chartTitle}
            aria-describedby="chart-hint"
            onKeyDown={move}
            onFocus={() => setActive((now) => now ?? days.length - 1)}
            onBlur={() => setActive(null)}
            onPointerLeave={() => setActive(null)}
            className="relative flex h-52 outline-offset-4"
          >
            {values.map((value) => (
              <div
                key={value}
                aria-hidden
                className={`absolute inset-x-0 h-px ${value ? "bg-line" : "bg-edge"}`}
                style={{ bottom: `${(value / top) * 100}%` }}
              />
            ))}
            {days.map((day, index) => (
              <div
                key={day.day}
                aria-hidden
                onPointerEnter={() => setActive(index)}
                onPointerDown={() => setActive(index)}
                className={`relative flex h-full min-w-0 flex-1 flex-col items-center justify-end ${
                  index === active ? "bg-ink/5" : ""
                }`}
              >
                <div
                  className="flex w-[70%] max-w-6 flex-col-reverse gap-[2px] overflow-hidden rounded-t-[4px]"
                  style={{ height: `${(total(day) / top) * 100}%` }}
                >
                  {series.map(({ key, color }) =>
                    day[key] ? (
                      <div
                        key={key}
                        className={`min-h-[2px] ${color}`}
                        style={{ flexGrow: day[key] }}
                      />
                    ) : null,
                  )}
                </div>
              </div>
            ))}
            {current && active !== null ? (
              <div
                className="border-line pointer-events-none absolute top-0 z-10 w-44 rounded-md border bg-white p-3 text-sm shadow-md"
                style={{
                  // Beside the column, on the side with more room.
                  [active < days.length / 2 ? "insetInlineStart" : "insetInlineEnd"]:
                    `${((active < days.length / 2 ? active + 1 : days.length - active) / days.length) * 100}%`,
                  marginInline: "0.5rem",
                }}
              >
                <p className="text-soft mb-1">{short.format(new Date(current.day))}</p>
                {series.map(({ key, label, color }) => (
                  <p key={key} className="flex items-center gap-2">
                    <span aria-hidden className={`h-[3px] w-3 ${color}`} />
                    <strong className="font-semibold tabular-nums">
                      {number.format(current[key])}
                    </strong>
                    <span className="text-soft">{label}</span>
                  </p>
                ))}
              </div>
            ) : null}
            <p className="sr-only" aria-live="polite">
              {current ? describe(current) : ""}
            </p>
          </div>
          <div aria-hidden className="text-soft mt-2 flex text-xs">
            {days.map((day, index) => (
              <span key={day.day} className="relative h-4 min-w-0 flex-1">
                {(days.length - 1 - index) % labelEvery === 0 ? (
                  <span
                    className={`absolute flex whitespace-nowrap ${
                      index === days.length - 1 ? "end-0" : "inset-x-0 justify-center"
                    }`}
                  >
                    <span>{short.format(new Date(day.day))}</span>
                  </span>
                ) : null}
              </span>
            ))}
          </div>
        </div>
      </div>
      <p id="chart-hint" className="text-soft text-sm">
        {t.dashboard.chartHint}
      </p>
      <details>
        <summary className="w-fit rounded-sm font-medium">{t.dashboard.showTable}</summary>
        <div
          className="mt-3 max-h-80 overflow-auto"
          tabIndex={0}
          role="region"
          aria-labelledby="chart"
        >
          <table className="w-full text-start text-sm tabular-nums">
            <thead className="bg-plane sticky top-0">
              <tr>
                {[t.dashboard.day, ...series.map(({ label }) => label)].map((label) => (
                  <th key={label} scope="col" className="px-3 py-2 text-start font-medium">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-line divide-y">
              {days.toReversed().map((day) => (
                <tr key={day.day}>
                  <th scope="row" className="px-3 py-2 text-start font-normal">
                    {short.format(new Date(day.day))}
                  </th>
                  {series.map(({ key }) => (
                    <td key={key} className="px-3 py-2">
                      {number.format(day[key])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}
