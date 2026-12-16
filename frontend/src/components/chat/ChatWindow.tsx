"use client";
import { useState } from "react";
import { askStream, FinalResponse, Language } from "@/lib/api";
import { detectLanguage, t } from "@/lib/i18n";
import LanguageSwitcher from "@/components/common/LanguageSwitcher";
import Loader from "@/components/common/Loader";
import MessageBubble, { ChatMessage } from "./MessageBubble";
import VoiceButton from "./VoiceButton";

export default function ChatWindow({ onResult }: { onResult?: (r: FinalResponse) => void }) {
  const [msgs, setMsgs] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState("");
  const [language, setLanguage] = useState<Language>("en");

  async function send() {
    if (!input.trim() || loading) return;
    const q = input;
    setInput("");
    setLoading(true);
    setProgress(t(language, "sending"));
    setMsgs((m) => [...m, { role: "user", text: q }]);

    // If the user typed/spoke Devanagari while the UI was in English, follow it.
    const detected = detectLanguage(q);
    const effectiveLang: Language = language === "en" && detected !== "en" ? detected : language;
    if (effectiveLang !== language) setLanguage(effectiveLang);

    try {
      // Consume the SSE stream; only the "answer" event carries the response.
      for await (const ev of askStream(q, effectiveLang)) {
        if (ev.type === "agent_start") {
          setProgress(t(effectiveLang, "thinking"));
        } else if (ev.type === "tool_start" || ev.type === "tool_done") {
          setProgress(t(effectiveLang, "sending"));
        } else if (ev.type === "answer") {
          setMsgs((m) => [...m, { role: "orca", text: ev.response.answer, data: ev.response }]);
          onResult?.(ev.response);
          break;
        }
      }
    } catch {
      setMsgs((m) => [...m, { role: "error", text: t(effectiveLang, "errorUnreachable") }]);
    } finally {
      setLoading(false);
      setProgress("");
    }
  }

  return (
    <div className="flex h-full flex-col gap-3 p-4">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b pb-2">
        <div>
          <h1 className="text-lg font-semibold">{t(language, "appTitle")}</h1>
          <p className="text-xs text-gray-500">{t(language, "tagline")}</p>
        </div>
        <LanguageSwitcher language={language} onChange={setLanguage} />
      </header>
      <div className="flex-1 space-y-3 overflow-y-auto">
        {msgs.length === 0 && (
          <p className="text-sm text-gray-500">{t(language, "notice")}</p>
        )}
        {msgs.map((m, i) => (
          <div key={i} className="flex flex-col">
            <MessageBubble message={m} language={language} />
          </div>
        ))}
        {loading && <Loader label={progress || t(language, "sending")} />}
      </div>
      <div className="flex flex-wrap gap-2">
        <VoiceButton language={language} onTranscript={(text) => setInput(text)} />
        <input
          className="min-w-0 flex-1 rounded border p-2"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && send()}
          placeholder={t(language, "askPlaceholder")}
        />
        <button
          className="rounded bg-blue-600 px-4 text-white disabled:opacity-50"
          disabled={loading}
          onClick={send}
        >
          {t(language, "askButton")}
        </button>
      </div>
    </div>
  );
}
