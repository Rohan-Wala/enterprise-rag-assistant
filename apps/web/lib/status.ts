import "server-only";

export type ServiceState = "up" | "degraded" | "down" | "unknown";

export interface ServiceStatus {
  name: string;
  state: ServiceState;
  detail: string;
}

export interface SystemStatus {
  checkedAt: string;
  services: ServiceStatus[];
  allUp: boolean;
}

interface ReadyBody {
  database: { ok: boolean; pgvector?: string | null; latency_ms?: number; error?: string };
  ollama: {
    ok: boolean;
    model?: string;
    model_available?: boolean;
    latency_ms?: number;
    error?: string;
  };
}

const AI_URL = process.env.AI_SERVICE_URL ?? "http://localhost:8000";
const TOKEN = process.env.AI_SERVICE_TOKEN ?? "";
const TIMEOUT_MS = 4000;

// All calls to FastAPI go through the Next.js server. The browser never sees
// AI_SERVICE_URL or the token.
function callAi(path: string, withToken = false): Promise<Response> {
  return fetch(`${AI_URL}${path}`, {
    cache: "no-store",
    signal: AbortSignal.timeout(TIMEOUT_MS),
    headers: withToken ? { Authorization: `Bearer ${TOKEN}` } : undefined,
  });
}

async function readReady(): Promise<ReadyBody | null> {
  try {
    // /health/ready answers 503 with a JSON body when a dependency is down.
    const res = await callAi("/health/ready");
    return (await res.json()) as ReadyBody;
  } catch {
    return null;
  }
}

async function checkHandshake(): Promise<ServiceStatus> {
  const name = "Service token";
  try {
    const res = await callAi("/internal/ping", true);
    if (res.ok) return { name, state: "up", detail: "The AI service accepted this app's token." };
    if (res.status === 401) {
      return {
        name,
        state: "down",
        detail: "Token rejected. Make AI_SERVICE_TOKEN in apps/web/.env.local match the root .env.",
      };
    }
    if (res.status === 503) {
      return { name, state: "down", detail: "The AI service has no token configured. Check the root .env." };
    }
    return { name, state: "down", detail: `Unexpected response (HTTP ${res.status}).` };
  } catch {
    return { name, state: "unknown", detail: "Not checked because the AI service is unreachable." };
  }
}

export async function getSystemStatus(): Promise<SystemStatus> {
  const [ready, handshake] = await Promise.all([readReady(), checkHandshake()]);
  const services: ServiceStatus[] = [
    { name: "Next.js server", state: "up", detail: "Serving this page." },
  ];

  if (!ready) {
    services.push(
      {
        name: "AI service",
        state: "down",
        detail: `Cannot reach ${AI_URL}. Start the stack with: make up`,
      },
      handshake,
      { name: "PostgreSQL + pgvector", state: "unknown", detail: "Not checked because the AI service is unreachable." },
      { name: "Ollama", state: "unknown", detail: "Not checked because the AI service is unreachable." },
    );
  } else {
    const { database, ollama } = ready;

    services.push(
      { name: "AI service", state: "up", detail: "FastAPI is responding." },
      handshake,
      database.ok
        ? {
            name: "PostgreSQL + pgvector",
            state: "up",
            detail: `pgvector ${database.pgvector}, answered in ${database.latency_ms} ms.`,
          }
        : { name: "PostgreSQL + pgvector", state: "down", detail: database.error ?? "Unavailable." },
    );

    if (!ollama.ok) {
      services.push({ name: "Ollama", state: "down", detail: ollama.error ?? "Unavailable." });
    } else if (!ollama.model_available) {
      services.push({
        name: "Ollama",
        state: "degraded",
        detail: `Running, but model ${ollama.model} is not installed. Run: make pull-model`,
      });
    } else {
      services.push({
        name: "Ollama",
        state: "up",
        detail: `Model ${ollama.model} is installed, answered in ${ollama.latency_ms} ms.`,
      });
    }
  }

  return {
    checkedAt: new Date().toISOString(),
    services,
    allUp: services.every((s) => s.state === "up"),
  };
}
