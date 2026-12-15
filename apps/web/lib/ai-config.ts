import "server-only";

// Server-side only. The browser never sees the AI service URL or its token.
export const AI_URL = process.env.AI_SERVICE_URL ?? "http://localhost:8000";
export const AI_TOKEN = process.env.AI_SERVICE_TOKEN ?? "";
