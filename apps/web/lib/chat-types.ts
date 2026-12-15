// Shared by the chat page and its stream reader. Contains no server-only code.

export type ChatRole = "user" | "assistant";

export interface ChatMessage {
  role: ChatRole;
  content: string;
}

export interface ChatStats {
  ttft_ms: number | null;
  total_ms: number;
  load_ms: number | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  tokens_per_second: number | null;
}

export type ChatEvent =
  | { type: "token"; text: string }
  | { type: "done"; stats: ChatStats }
  | { type: "error"; message: string };
