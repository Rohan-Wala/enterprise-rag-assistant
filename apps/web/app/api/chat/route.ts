import { AI_TOKEN, AI_URL } from "@/lib/ai-config";
import type { ChatMessage } from "@/lib/chat-types";

export const dynamic = "force-dynamic";

const MAX_MESSAGES = 40;
const MAX_CONTENT_CHARS = 4000;

function jsonError(message: string, status: number) {
  return Response.json({ error: message }, { status });
}

// Validate here as well as in FastAPI: reject bad input before it travels further.
// Only "user" and "assistant" turns are accepted. The system prompt lives on the server.
function parseMessages(body: unknown): ChatMessage[] | null {
  const messages = (body as { messages?: unknown } | null)?.messages;
  if (!Array.isArray(messages) || messages.length === 0 || messages.length > MAX_MESSAGES) return null;

  const parsed: ChatMessage[] = [];
  for (const item of messages) {
    const { role, content } = (item ?? {}) as { role?: unknown; content?: unknown };
    if (role !== "user" && role !== "assistant") return null;
    if (typeof content !== "string") return null;
    const trimmed = content.trim();
    if (trimmed.length === 0 || trimmed.length > MAX_CONTENT_CHARS) return null;
    parsed.push({ role, content: trimmed });
  }
  return parsed[parsed.length - 1].role === "user" ? parsed : null;
}

// Phase 5 will verify the user's session here and pass tenant and user identity to FastAPI.
export async function POST(request: Request) {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return jsonError("The request body must be JSON.", 400);
  }

  const messages = parseMessages(body);
  if (!messages) {
    return jsonError(
      `Send 1 to ${MAX_MESSAGES} messages of up to ${MAX_CONTENT_CHARS} characters, ending with a user message.`,
      400,
    );
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${AI_URL}/v1/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${AI_TOKEN}` },
      body: JSON.stringify({ messages }),
      // Aborts the upstream request when the browser disconnects or presses Stop,
      // which lets FastAPI cancel generation in Ollama.
      signal: request.signal,
      cache: "no-store",
    });
  } catch {
    if (request.signal.aborted) return new Response(null, { status: 499 });
    return jsonError("The AI service is not reachable. Is the stack running? Try: make up", 502);
  }

  if (!upstream.ok || !upstream.body) {
    console.error(`AI service answered HTTP ${upstream.status} for /v1/chat`);
    const credentials = upstream.status === 401 || upstream.status === 503;
    return jsonError(
      credentials
        ? "The AI service rejected this app's credentials. Check AI_SERVICE_TOKEN."
        : "The AI service could not start the reply.",
      502,
    );
  }

  return new Response(upstream.body, {
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      // no-transform keeps compression and proxies from buffering the stream.
      "Cache-Control": "no-cache, no-transform",
      "X-Accel-Buffering": "no",
    },
  });
}
