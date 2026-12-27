import { describe, expect, it } from "vitest";
import { copyText, splitCitations, toTurns } from "./answer";
import type { Citation, Message } from "./types";

const message = (role: Message["role"], status: Message["status"] = null): Message => ({
  id: role + status,
  role,
  content: "",
  status,
  citations: [],
  feedback: null,
  created_at: "",
});

describe("answers", () => {
  it("splits citations from text", () => {
    expect(splitCitations("25 days [1][12]. See [note] 5].")).toEqual([
      { text: "25 days " },
      { number: 1 },
      { number: 12 },
      { text: ". See [note] 5]." },
    ]);
  });

  it("pairs questions with answers and leaves failed ones open", () => {
    const turns = toTurns([
      message("user"),
      message("assistant", "answered"),
      message("user"),
      message("user"),
      message("assistant", "error"),
      message("user"),
      message("assistant", "not_found"),
    ]);
    expect(turns.map((turn) => turn.answer?.status ?? null)).toEqual([
      "answered",
      null,
      null,
      "not_found",
    ]);
  });

  it("copies an answer with its sources", () => {
    const base: Citation = {
      number: 1,
      chunk_id: null,
      document_id: null,
      document_name: "HR.pdf",
      page: 3,
      section: "Leave",
    };
    const word = { ...base, number: 2, document_name: "Guide.docx", page: null };
    expect(copyText("25 days [1][2].", [base, word], (n) => `page ${n}`)).toBe(
      "25 days [1][2].\n\n[1] HR.pdf, page 3\n[2] Guide.docx, Leave",
    );
  });
});
