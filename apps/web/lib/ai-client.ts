import "server-only";

import { AI_TOKEN, AI_URL } from "@/lib/ai-config";
import { identityHeaders } from "@/lib/identity";

// Calls the AI service on behalf of the current user: service token plus tenant identity.
export function aiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${AI_TOKEN}`);
  for (const [name, value] of Object.entries(identityHeaders())) headers.set(name, value);
  return fetch(`${AI_URL}${path}`, { ...init, headers, cache: "no-store" });
}
