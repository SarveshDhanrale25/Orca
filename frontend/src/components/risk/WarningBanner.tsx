import type { Language, WarningItem } from "@/lib/api";
import { t } from "@/lib/i18n";

export default function WarningBanner({
  warnings,
  language = "en",
}: {
  warnings: WarningItem[];
  language?: Language;
}) {
  if (!warnings || warnings.length === 0) return null;
  return (
    <div className="rounded bg-red-100 p-2">
      <strong>{t(language, "officialWarnings")}</strong>
      <ul className="mt-1 list-disc pl-5 text-sm text-red-900">
        {warnings.map((w, i) => (
          <li key={i}>
            {w.source}: {w.text}
            {w.severity ? ` (${w.severity})` : ""}
            {w.issued_at ? ` - issued ${w.issued_at}` : ""}
          </li>
        ))}
      </ul>
    </div>
  );
}
