import type { ChatEvent } from "./chat-types";

function parseFrame(frame: string): ChatEvent | null {
  const data = frame
    .split("\n")
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice(5).trimStart())
    .join("\n");
  if (!data) return null; // comment or keep-alive frame

  try {
    const event = JSON.parse(data) as ChatEvent;
    return event.type === "token" || event.type === "done" || event.type === "error" ? event : null;
  } catch {
    return null;
  }
}

/**
 * Reads Server-Sent Events from a fetch() body. EventSource cannot be used here
 * because it only supports GET requests.
 */
export async function* readChatEvents(stream: ReadableStream<Uint8Array>): AsyncGenerator<ChatEvent> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const event = parseFrame(buffer.slice(0, boundary));
        buffer = buffer.slice(boundary + 2);
        if (event) yield event;
        boundary = buffer.indexOf("\n\n");
      }
    }

    const tail = parseFrame((buffer + decoder.decode()).trim());
    if (tail) yield tail;
  } finally {
    // Stop reading if the consumer bails out early (for example on an error event).
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}
