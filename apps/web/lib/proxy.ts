import "server-only";

import { aiFetch } from "@/lib/ai-client";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// Validate ids before they are placed into an upstream URL path.
export function isUuid(value: string): boolean {
  return UUID.test(value);
}

export function jsonError(message: string, status: number): Response {
  return Response.json({ error: message }, { status });
}

async function errorFrom(upstream: Response): Promise<Response> {
  let detail: string | null = null;
  try {
    const body = (await upstream.json()) as { detail?: unknown };
    if (typeof body.detail === "string") detail = body.detail;
  } catch {
    // not JSON; fall through to the generic messages
  }

  if (upstream.status === 401) {
    return jsonError("The AI service rejected this app's credentials. Check AI_SERVICE_TOKEN.", 502);
  }
  if (upstream.status === 422) return jsonError("The request was not valid.", 400);
  // The AI service writes these messages for end users, so they are passed through.
  if (detail && (upstream.status === 503 || (upstream.status >= 400 && upstream.status < 500))) {
    return jsonError(detail, upstream.status);
  }
  return jsonError("The AI service could not complete the request.", 502);
}

export async function relay(upstream: Response): Promise<Response> {
  if (!upstream.ok) return errorFrom(upstream);
  if (upstream.status === 204) return new Response(null, { status: 204 });
  return new Response(upstream.body, {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
}

// Forward a request to the AI service and translate the outcome for the browser.
export async function proxy(path: string, init?: RequestInit): Promise<Response> {
  let upstream: Response;
  try {
    upstream = await aiFetch(path, init);
  } catch {
    return jsonError("The AI service is not reachable. Is the stack running? Try: make up", 502);
  }
  return relay(upstream);
}
