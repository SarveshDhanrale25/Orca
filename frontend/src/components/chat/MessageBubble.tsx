"use client";
import type { FinalResponse, Language } from "@/lib/api";
import { t } from "@/lib/i18n";
import EvidencePanel from "@/components/evidence/EvidencePanel";
import RiskIndicator from "@/components/risk/RiskIndicator";
import WarningBanner from "@/components/risk/WarningBanner";

export type ChatMessage = {
  role: "user" | "orca" | "error";
  text: string;
  data?: FinalResponse;
};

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

function isInsufficient(data: FinalResponse | undefined, language: Language): boolean {
  if (!data) return false;
  const joined = `${data.answer} ${data.caveats.join(" ")}`;
  const markers = [
    "can't answer",
    "not enough data",
    "No data is available",
    "No data was queried",
    "उत्तर नहीं दे सकता",
    "उत्तर देऊ शकत नाही",
    "डेटा उपलब्ध नहीं",
    "डेटा उपलब्ध नाही",
    t(language, "answerNeedsInfo"),
    t(language, "answerNoData"),
  ];
  return markers.some((m) => joined.includes(m));
}

export default function MessageBubble({
  message,
  language,
}: {
  message: ChatMessage;
  language: Language;
}) {
  if (message.role === "user") {
    return (
      <div className="inline-block max-w-[80%] self-end rounded bg-blue-600 p-3 text-white">
        {message.text}
      </div>
    );
  }

  if (message.role === "error") {
    return (
      <div className="inline-block max-w-[80%] self-start rounded bg-red-50 p-3 text-red-700">
        {message.text}
      </div>
    );
  }

  const data = message.data;
  return (
    <div className="flex max-w-[90%] flex-col gap-2 self-start">
      {/* Official warnings always come first, above any model-based output. */}
      {data && data.warnings.length > 0 && (
        <WarningBanner warnings={data.warnings} language={language} />
      )}
      <div className="rounded bg-gray-100 p-3">
        <p className="whitespace-pre-wrap">{message.text}</p>
      </div>
      {data && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {isDemoData(data) && (
            <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-800">
              {t(language, "demoData")}
            </span>
          )}
          <span>
            {t(language, "confidence")}: {answerConfidence(data)}
          </span>
          {hasOpenMeteo(data) && (
            <a
              className="text-blue-600 underline"
              href="https://open-meteo.com/"
              target="_blank"
              rel="noreferrer"
            >
              {t(language, "openMeteoCredit")}
            </a>
          )}
          {isStale(data) && (
            <span className="rounded bg-red-100 px-2 py-0.5 text-red-800">
              {t(language, "dataStale")}
            </span>
          )}
          {isInsufficient(data, language) && (
            <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-800">
              {t(language, "insufficientData")}
            </span>
          )}
        </div>
      )}
      {data?.risk && (
        <RiskIndicator
          risk={data.risk as { level?: unknown; risk_level?: unknown; status?: unknown }}
          language={language}
        />
      )}
      {data && data.evidence.length > 0 && (
        <EvidencePanel evidence={data.evidence} language={language} />
      )}
      {data && data.caveats.length > 0 && (
        <div className="text-xs text-gray-500">
          <strong>{t(language, "caveats")}:</strong>
          <ul className="mt-0.5 list-disc pl-4">
            {data.caveats.map((c, i) => (
              <li key={i}>{c}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
