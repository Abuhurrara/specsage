import { describe, expect, it } from "vitest";
import { readEvents, type ServerEvent } from "./sse";

async function read(...pieces: (string | Uint8Array)[]) {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const piece of pieces) {
        controller.enqueue(typeof piece === "string" ? encoder.encode(piece) : piece);
      }
      controller.close();
    },
  });
  const events: ServerEvent[] = [];
  for await (const event of readEvents(body)) events.push(event);
  return events;
}

describe("readEvents", () => {
  it("reads events and skips keep-alive comments", async () => {
    expect(await read("event: delta\ndata: a\n\n: ping\n\nevent: done\ndata: b\n\n")).toEqual([
      { event: "delta", data: "a" },
      { event: "done", data: "b" },
    ]);
  });

  it("gives the same result wherever the network cuts the stream", async () => {
    const bytes = new TextEncoder().encode(
      "event: delta\r\ndata: إجازة سنوية\r\n\r\ndata: x\r\n\r\n",
    );
    for (let cut = 1; cut < bytes.length; cut++) {
      expect(await read(bytes.slice(0, cut), bytes.slice(cut)), `cut at ${cut}`).toEqual([
        { event: "delta", data: "إجازة سنوية" },
        { event: "message", data: "x" },
      ]);
    }
  });

  it("joins data lines and drops an unfinished event", async () => {
    expect(await read("data: a\ndata: b\n\ndata: cut off")).toEqual([
      { event: "message", data: "a\nb" },
    ]);
  });
});
