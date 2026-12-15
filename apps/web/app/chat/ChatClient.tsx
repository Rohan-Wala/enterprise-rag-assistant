"use client";

import { useEffect, useRef, useState } from "react";

import type { ChatMessage, ChatStats } from "@/lib/chat-types";
import { readChatEvents } from "@/lib/sse";

interface Turn extends ChatMessage {
  id: number;
  stats?: ChatStats;
  stopped?: boolean;
}

type Phase = "idle" | "waiting" | "streaming";

async function errorFromResponse(res: Response): Promise<string> {
  try {
    const body = (await res.json()) as { error?: string };
    if (body.error) return body.error;
  } catch {
    // fall through to the generic message
  }
  return `The server answered HTTP ${res.status}.`;
}

function formatSeconds(ms: number | null): string | null {
  return ms === null ? null : `${(ms / 1000).toFixed(1)} s`;
}

function statsLine(stats: ChatStats): string {
  const parts: string[] = [];
  const first = formatSeconds(stats.ttft_ms);
  if (first) parts.push(`First token in ${first}`);
  if (stats.tokens_per_second)
    parts.push(`${stats.tokens_per_second} tokens/s`);
  if (stats.prompt_tokens) parts.push(`${stats.prompt_tokens} prompt tokens`);
  if (stats.load_ms) parts.push(`model load ${formatSeconds(stats.load_ms)}`);
  return parts.length ? parts.join(", ") + "." : "";
}

export default function ChatClient() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState<string | null>(null);

  const nextId = useRef(1);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const stickToBottom = useRef(true);

  const busy = phase !== "idle";

  // Follow the reply as it grows, unless the person has scrolled up to read.
  useEffect(() => {
    const onScroll = () => {
      const distance =
        document.documentElement.scrollHeight -
        window.scrollY -
        window.innerHeight;
      stickToBottom.current = distance < 160;
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (stickToBottom.current)
      bottomRef.current?.scrollIntoView({ block: "end" });
  }, [turns]);

  // Leaving the page cancels any reply in progress.
  useEffect(() => () => abortRef.current?.abort(), []);

  async function streamReply(history: Turn[]) {
    const replyId = nextId.current++;
    const controller = new AbortController();
    abortRef.current = controller;

    setError(null);
    setPhase("waiting");
    stickToBottom.current = true;
    setTurns([...history, { id: replyId, role: "assistant", content: "" }]);

    const patchReply = (update: (turn: Turn) => Turn) =>
      setTurns((current) =>
        current.map((t) => (t.id === replyId ? update(t) : t)),
      );

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          messages: history.map(({ role, content }) => ({ role, content })),
        }),
        signal: controller.signal,
      });
      if (!res.ok || !res.body) throw new Error(await errorFromResponse(res));

      for await (const event of readChatEvents(res.body)) {
        if (event.type === "token") {
          setPhase("streaming");
          patchReply((t) => ({ ...t, content: t.content + event.text }));
        } else if (event.type === "done") {
          patchReply((t) => ({ ...t, stats: event.stats }));
        } else {
          throw new Error(event.message);
        }
      }
    } catch (err) {
      if (controller.signal.aborted) {
        patchReply((t) => ({ ...t, stopped: true }));
      } else {
        setError(err instanceof Error ? err.message : "Something went wrong.");
      }
    } finally {
      // Drop an empty reply bubble (error or stop before the first token).
      setTurns((current) =>
        current.filter((t) => !(t.id === replyId && t.content === "")),
      );
      setPhase("idle");
      abortRef.current = null;
    }
  }

  function send() {
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    void streamReply([
      ...turns,
      { id: nextId.current++, role: "user", content: text },
    ]);
  }

  function retry() {
    if (busy || turns.length === 0 || turns[turns.length - 1].role !== "user")
      return;
    void streamReply(turns);
  }

  function newChat() {
    abortRef.current?.abort();
    setTurns([]);
    setError(null);
    setDraft("");
  }

  const canRetry =
    !busy &&
    error !== null &&
    turns.length > 0 &&
    turns[turns.length - 1].role === "user";

  return (
    <div className="chat-page">
      <header className="chat-head">
        <h1 className="chat-title">Chat</h1>
        <nav className="chat-nav">
          <a className="link" href="/">
            Stack status
          </a>
          <button
            type="button"
            className="button button-quiet"
            onClick={newChat}
            disabled={turns.length === 0 && !busy}
          >
            New chat
          </button>
        </nav>
      </header>

      <div className="log" role="log" aria-live="polite" aria-busy={busy}>
        {turns.length === 0 && !busy && (
          <p className="empty">
            Ask anything. The model runs on this machine, so the first reply
            after a pause takes longer while it loads.
          </p>
        )}

        {turns.map((turn) => (
          <article
            key={turn.id}
            className={
              turn.role === "user" ? "turn turn-user" : "turn turn-assistant"
            }
          >
            {turn.role === "assistant" && turn.content === "" ? (
              <p className="waiting">Waiting for the model…</p>
            ) : (
              <p className="turn-text">{turn.content}</p>
            )}
            {turn.stopped && <p className="turn-meta">Stopped.</p>}
            {turn.stats && <p className="turn-meta">{statsLine(turn.stats)}</p>}
          </article>
        ))}

        {error && (
          <div className="error" role="alert">
            <p>{error}</p>
            {canRetry && (
              <button
                type="button"
                className="button button-quiet"
                onClick={retry}
              >
                Try again
              </button>
            )}
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <div className="composer">
        <div className="composer-row">
          <label htmlFor="message" className="visually-hidden">
            Message
          </label>
          <textarea
            id="message"
            className="field"
            rows={2}
            maxLength={4000}
            placeholder="Type a message. Enter sends, Shift+Enter adds a line."
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                send();
              }
            }}
          />
          {busy ? (
            <button
              type="button"
              className="button"
              onClick={() => abortRef.current?.abort()}
            >
              Stop
            </button>
          ) : (
            <button
              type="button"
              className="button"
              onClick={send}
              disabled={draft.trim() === ""}
            >
              Send
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
