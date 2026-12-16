export type Language = "en" | "hi" | "mr";

export type Evidence = {
  evidence_id?: string | null;
  source: string;
  timestamp: string;            // IST, ISO-8601 with +05:30
  freshness: "fresh" | "aging" | "stale" | "unknown";
  is_fixture: boolean;          // true = demo fixture, not live data
  coverage?: string | null;
  confidence?: "low" | "medium" | "high" | null;
  reason?: string | null;
};

export type WarningItem = {
  source: string;
  text: string;
  severity?: string | null;
  issued_at?: string | null;
};

// Route, PFZ and geofence layers will carry other fields, so only `type` is required.
export type MapLayer = {
  type: string;
  name?: string;
  lat?: number;
  lon?: number;
  [key: string]: unknown;
};

export type MarkerLayer = MapLayer & { type: "marker"; lat: number; lon: number };

export function isMarker(layer: MapLayer): layer is MarkerLayer {
  return layer.type === "marker" && typeof layer.lat === "number" && typeof layer.lon === "number";
}

export type FinalResponse = {
  answer: string;
  language: string;
  warnings: WarningItem[];
  risk?: Record<string, unknown> | null;
  map_layers: MapLayer[];
  evidence: Evidence[];
  caveats: string[];
};

export class ApiError extends Error {
  status?: number;
  constructor(message: string, status?: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

const API = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");
const TIMEOUT_MS = 30_000;

export async function ask(
  query: string,
  language: Language = "en",
  signal?: AbortSignal,
): Promise<FinalResponse> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  signal?.addEventListener("abort", () => controller.abort(), { once: true });

  try {
    const r = await fetch(`${API}/query`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, language }),
      signal: controller.signal,
    });

    if (!r.ok) {
      throw new ApiError(
        r.status >= 500
          ? "ORCA hit a server error. Please try again."
          : "ORCA could not understand that request.",
        r.status,
      );
    }
    return (await r.json()) as FinalResponse;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if (e instanceof DOMException && e.name === "AbortError") {
      throw new ApiError("The request took too long. Please try again.");
    }
    throw new ApiError("Could not reach the ORCA server. Is the backend running?");
  } finally {
    clearTimeout(timer);
  }
}

export type StreamEvent =
  | { type: "agent_start"; agent: string }
  | { type: "tool_start"; tool: string }
  | { type: "tool_done"; tool: string }
  | { type: "answer"; response: FinalResponse };

export async function* askStream(
  query: string,
  language: Language = "en",
  signal?: AbortSignal,
): AsyncGenerator<StreamEvent> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  signal?.addEventListener("abort", () => controller.abort(), { once: true });

  try {
    const r = await fetch(`${API}/query?stream=true`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify({ query, language }),
      signal: controller.signal,
    });

    if (!r.ok) {
      throw new ApiError(
        r.status >= 500
          ? "ORCA hit a server error. Please try again."
          : "ORCA could not understand that request.",
        r.status,
      );
    }
    if (!r.body) {
      throw new ApiError("Streaming is not supported by this server.");
    }

    const reader = r.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let sep: number;
      while ((sep = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, sep);
        buffer = buffer.slice(sep + 2);
        for (const line of block.split("\n")) {
          if (!line.startsWith("data:")) continue;
          const payload = JSON.parse(line.slice(5).trim()) as StreamEvent;
          yield payload;
        }
      }
    }
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if (e instanceof DOMException && e.name === "AbortError") {
      throw new ApiError("The request took too long. Please try again.");
    }
    throw new ApiError("Could not reach the ORCA server. Is the backend running?");
  } finally {
    clearTimeout(timer);
  }
}