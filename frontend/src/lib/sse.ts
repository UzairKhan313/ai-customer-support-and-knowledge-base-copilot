/**
 * Minimal Server-Sent Events reader. The browser's EventSource can only send GET requests
 * without headers, but POST /chat/stream needs a body and the Authorization header, so we
 * read the fetch() response body ourselves.
 *
 * Wire format: blocks separated by a blank line, e.g.
 *   event: token
 *   data: {"text": "Hello"}
 */
export type SSEEvent = { event: string; data: unknown };

export function parseSSEBlock(block: string): SSEEvent | null {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith(":")) continue; // comment = keep-alive ping
    const colon = line.indexOf(":");
    if (colon === -1) continue;
    const field = line.slice(0, colon);
    const value = line.slice(colon + 1).replace(/^ /, "");
    if (field === "event") event = value;
    else if (field === "data") data.push(value);
  }
  if (data.length === 0) return null;
  return { event, data: JSON.parse(data.join("\n")) };
}

/** Calls onEvent for every event, in order, until the stream ends. */
export async function readSSE(response: Response, onEvent: (event: SSEEvent) => void) {
  if (!response.body) throw new Error("This response has no body to stream");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value.replaceAll("\r\n", "\n");
    // A network chunk can end in the middle of an event: keep the rest for the next chunk
    let boundary = buffer.indexOf("\n\n");
    while (boundary !== -1) {
      const parsed = parseSSEBlock(buffer.slice(0, boundary));
      buffer = buffer.slice(boundary + 2);
      if (parsed) onEvent(parsed);
      boundary = buffer.indexOf("\n\n");
    }
  }
}
