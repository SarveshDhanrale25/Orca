import type { Evidence, Language } from "@/lib/api";
import { t } from "@/lib/i18n";
import SourceBadge from "./SourceBadge";
import FreshnessTag from "./FreshnessTag";

export default function EvidencePanel({
  evidence,
  language = "en",
}: {
  evidence: Evidence[];
  language?: Language;
}) {
  if (!evidence || evidence.length === 0) return null;
  return (
    <div className="rounded border p-3">
      <h3 className="font-semibold">{t(language, "evidence")}</h3>
      <ul className="mt-1 space-y-2 text-sm">
        {evidence.map((e, i) => (
          <li key={i} className="rounded bg-gray-50 p-2">
            <div className="flex flex-wrap items-center gap-2">
              <SourceBadge source={e.source} />
              <FreshnessTag freshness={e.freshness} />
              {e.is_fixture && (
                <span className="rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-800">
                  {t(language, "demoData")}
                </span>
              )}
            </div>
            <div className="mt-1 text-xs text-gray-600">
              <div>
                {t(language, "timestamp")}: {e.timestamp}
              </div>
              {e.coverage && (
                <div>
                  {t(language, "coverage")}: {e.coverage}
                </div>
              )}
              {e.confidence && (
                <div>
                  {t(language, "confidence")}: {e.confidence}
                </div>
              )}
              {e.reason && (
                <div>
                  {t(language, "reason")}: {e.reason}
                </div>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
