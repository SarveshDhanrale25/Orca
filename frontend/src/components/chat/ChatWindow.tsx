"use client";
import { useState } from "react";
import { askStream, FinalResponse } from "@/lib/api";

type Msg = { role: "user" | "orca" | "error"; text: string; data?: FinalResponse };

function isDemoData(data: FinalResponse | undefined): boolean {
  return !!data && data.evidence.some((e) => e.is_fixture);
}

function answerConfidence(data: FinalResponse | undefined): string {
  if (!data || data.evidence.length === 0) return "unknown";
  if (data.evidence.some((e) => e.confidence === "high")) return "high";
  if (data.evidence.some((e) => e.confidence === "medium")) return "medium";
  if (data.evidence.some((e) => e.confidence === "low")) return "low";
  return "unknown";
}

function hasOpenMeteo(data: FinalResponse | undefined): boolean {
  return !!data && data.evidence.some((e) => e.source === "Open-Meteo");
}

function isStale(data: FinalResponse | undefined): boolean {
  return !!data && data.evidence.some((e) => e.freshness === "stale");
}

function isInsufficient(data: FinalResponse | undefined): boolean {
  if (!data) return false;
  const joined = data.answer + " " + data.caveats.join(" ");
  return joined.includes("can't answer") || joined.includes("not enough data");
}

export default function ChatWindow({ onResult }: { onResult?: (r: FinalResponse) => void }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  async function send() {
    if (!input.trim() || loading) return;
    const q = input; setInput(""); setLoading(true);
    setMsgs((m) => [...m, { role: "user", text: q }]);
    try {
      // Consume the SSE stream; only the "answer" event carries the response.
      for await (const ev of askStream(q)) {
        if (ev.type === "answer") {
          setMsgs((m) => [...m, { role: "orca", text: ev.response.answer, data: ev.response }]);
          onResult?.(ev.response);
          break;
        }
      }
    } catch {
      setMsgs((m) => [...m, { role: "error", text: "Could not reach ORCA. Please try again." }]);
    } finally { setLoading(false); }
  }

  return (
    <div className="flex h-full flex-col gap-3 p-4">
      <div className="flex-1 space-y-3 overflow-y-auto">
        {msgs.map((m, i) => (
          <div key={i} className="flex flex-col">
            {m.role === "user" ? (
              <div className="inline-block max-w-[80%] self-end rounded p-3 bg-blue-600 text-white">{m.text}</div>
            ) : (
              <>
                {/* Official warnings always first, above any model-based output. */}
                {m.data?.warnings.map((w, j) => (
                  <div key={`w${j}`} className="mb-1 rounded bg-red-100 p-2 text-sm text-red-900">
                    Warning: {w.source}: {w.text}
                  </div>
                ))}
                <div className={`inline-block max-w-[80%] rounded p-3 ${m.role === "error" ? "bg-red-50 text-red-700" : "bg-gray-100"}`}>
                  {m.text}
                </div>
              </>
            )}
            {m.data && (
              <div className="mt-1 flex flex-wrap items-center gap-2 text-xs">
                {isDemoData(m.data) && (
                  <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-800">DEMO DATA</span>
                )}
                <span>Confidence: {answerConfidence(m.data)}</span>
                {hasOpenMeteo(m.data) && (
                  <a className="text-blue-600 underline" href="https://open-meteo.com/" target="_blank" rel="noreferrer">
                    Data from Open-Meteo
                  </a>
                )}
                {isStale(m.data) && (
                  <span className="rounded bg-red-100 px-2 py-0.5 text-red-800">Data is stale</span>
                )}
                {isInsufficient(m.data) && (
                  <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-800">Insufficient data</span>
                )}
              </div>
            )}
            {m.data && (
              <ul className="mt-1 text-xs text-gray-500">
                {m.data.evidence.map((e, k) => (
                  <li key={k}>{e.source} | {e.timestamp} | {e.freshness}</li>
                ))}
                {m.data.caveats.map((c, k) => <li key={`c${k}`}>Caveat: {c}</li>)}
              </ul>
            )}
          </div>
        ))}
        {loading && <div className="text-sm text-gray-400">ORCA is checking the data...</div>}
      </div>
      <div className="flex gap-2">
        <input className="flex-1 rounded border p-2" value={input}
          onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === "Enter" && send()}
          placeholder="Marine conditions near Mumbai tomorrow 6 AM?" />
        <button className="rounded bg-blue-600 px-4 text-white" onClick={send}>Ask</button>
      </div>
    </div>
  );
}
