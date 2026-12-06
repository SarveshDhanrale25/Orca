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