import type { Language } from "@/lib/api";
import { t } from "@/lib/i18n";

type RiskLike = {
  level?: unknown;
  risk_level?: unknown;
  status?: unknown;
  model_label?: unknown;
};

export default function RiskIndicator({
  risk,
  language = "en",
}: {
  risk?: RiskLike | null;
  language?: Language;
}) {
  if (!risk) return null;
  const level = risk.level ?? risk.risk_level ?? risk.status;
  if (typeof level !== "string") return null;
  return (
    <div className="rounded bg-blue-50 p-2 text-sm text-blue-900">
      <div>
        {t(language, "risk")}: {level}
      </div>
      <div className="mt-1 text-xs">{t(language, "riskNote")}</div>
    </div>
  );
}
