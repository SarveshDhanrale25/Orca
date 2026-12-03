"use client";
import { useState } from "react";
import { ask, FinalResponse } from "@/lib/api";

type Msg = { role: "user" | "orca" | "error"; text: string; data?: FinalResponse };

export default function ChatWindow({ onResult }: { onResult?: (r: FinalResponse) => void }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  async function send() {
    if (!input.trim() || loading) return;
    const q = input; setInput(""); setLoading(true);
    setMsgs((m) => [...m, { role: "user", text: q }]);
    try {
      const data = await ask(q);
      setMsgs((m) => [...m, { role: "orca", text: data.answer, data }]);
      onResult?.(data);
    } catch {
      setMsgs((m) => [...m, { role: "error", text: "Could not reach ORCA. Please try again." }]);
    } finally { setLoading(false); }
  }

  return (
    <div className="flex h-full flex-col gap-3 p-4">
      <div className="flex-1 space-y-3 overflow-y-auto">
        {msgs.map((m, i) => (
          <div key={i} className={m.role === "user" ? "text-right" : ""}>
            {m.data?.warnings.map((w, j) => (
              <div key={j} className="mb-1 rounded bg-red-100 p-2 text-sm text-red-900">
                ⚠ {w.source}: {w.text}
              </div>
            ))}
            <div className={`inline-block rounded p-3 ${m.role === "user" ? "bg-blue-600 text-white"
              : m.role === "error" ? "bg-red-50 text-red-700" : "bg-gray-100"}`}>{m.text}</div>
            {m.data && (
              <ul className="mt-1 text-xs text-gray-500">
                {m.data.evidence.map((e, k) => (
                  <li key={k}>{e.source} · {e.timestamp} · {e.freshness}</li>))}
                {m.data.caveats.map((c, k) => <li key={`c${k}`}>ℹ {c}</li>)}
              </ul>)}
          </div>))}
        {loading && <div className="text-sm text-gray-400">ORCA is checking the data…</div>}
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