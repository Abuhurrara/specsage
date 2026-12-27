import type { Citation, Message } from "./types";

export type Part = { text: string } | { number: number };

/** Splits an answer into text and citation markers such as [2]. */
export function splitCitations(text: string): Part[] {
  return text
    .split(/(\[\d{1,3}\])/)
    .filter(Boolean)
    .map((part) => {
      const number = /^\[(\d{1,3})\]$/.exec(part)?.[1];
      return number ? { number: Number(number) } : { text: part };
    });
}

export interface Turn {
  question: Message;
  /** Null when an error happened or the person stopped waiting. */
  answer: Message | null;
}

/** Pairs every question with its answer. */
export function toTurns(messages: Message[]): Turn[] {
  return messages.flatMap((message, index) => {
    if (message.role !== "user") return [];
    const next = messages[index + 1];
    const answered = next?.role === "assistant" && next.status !== "error";
    return [{ question: message, answer: answered ? next : null }];
  });
}

/** The answer as plain text, with its sources listed below. */
export function copyText(answer: string, citations: Citation[], page: (n: number) => string) {
  if (!citations.length) return answer;
  const sources = citations.map((citation) => {
    const place = citation.page ? page(citation.page) : citation.section;
    return `[${citation.number}] ${[citation.document_name, place].filter(Boolean).join(", ")}`;
  });
  return `${answer}\n\n${sources.join("\n")}`;
}
