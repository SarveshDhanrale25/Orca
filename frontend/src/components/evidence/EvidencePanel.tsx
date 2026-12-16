import { Evidence } from "@/lib/api";
import SourceBadge from "./SourceBadge";
import FreshnessTag from "./FreshnessTag";

export default function EvidencePanel({ evidence }: { evidence: Evidence[] }) {
  if (!evidence || evidence.length === 0) return null;
  return (
    <div className="rounded border p-3">
      <h3 className="font-semibold">Evidence</h3>
      <ul className="mt-1 space-y-2 text-sm">
        {evidence.map((e, i) => (
          <li key={i} className="rounded bg-gray-50 p-2">
            <div className="flex flex-wrap items-center gap-2">
              <SourceBadge source={e.source} />
              <FreshnessTag freshness={e.freshness} />
              {e.is_fixture && <span className="rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-800">DEMO DATA</span>}
            </div>
            <div className="mt-1 text-xs text-gray-600">
              <div>Timestamp: {e.timestamp}</div>
              {e.coverage && <div>Coverage: {e.coverage}</div>}
              {e.confidence && <div>Confidence: {e.confidence}</div>}
              {e.reason && <div>Reason: {e.reason}</div>}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
