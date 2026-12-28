export interface ServerEvent {
  event: string;
  data: string;
}

/** Reads server-sent events from a response. Comments, such as keep-alives, are skipped. */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<ServerEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      // A line break can arrive in two pieces, so a trailing \r waits for the next one.
      const complete = done ? buffer.length : buffer.length - (buffer.endsWith("\r") ? 1 : 0);
      const text = buffer.slice(0, complete).replace(/\r\n?/g, "\n");
      const blocks = text.split("\n\n");
      buffer = (blocks.pop() ?? "") + buffer.slice(complete);
      for (const block of blocks) {
        const event = parse(block);
        if (event) yield event;
      }
      if (done) return;
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}

function parse(block: string): ServerEvent | null {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    const [, field, value = ""] = /^([^:]*)(?:: ?(.*))?$/.exec(line) ?? [];
    if (field === "event") event = value;
    if (field === "data") data.push(value);
  }
  return data.length ? { event, data: data.join("\n") } : null;
}
