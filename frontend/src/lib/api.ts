export type Evidence = { source: string; timestamp: string; freshness: string; coverage?: string };
export type FinalResponse = {
  answer: string; language: string;
  warnings: { source: string; text: string }[];
  map_layers: { type: string; name: string; lat: number; lon: number }[];
  evidence: Evidence[]; caveats: string[];
};

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export async function ask(query: string, language = "en"): Promise<FinalResponse> {
  const r = await fetch(`${API}/query`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, language }),
  });
  if (!r.ok) throw new Error(`API error ${r.status}`);
  return r.json();
}