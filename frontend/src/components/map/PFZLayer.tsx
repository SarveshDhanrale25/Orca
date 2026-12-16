import type { Language } from "@/lib/api";
import { t } from "@/lib/i18n";

type PFZLayerProps = {
  data?: unknown;
  visible?: boolean;
  language?: Language;
};

// PFZ = "suitability, not guarantee of fish presence".
export default function PFZLayer({ data, visible = true, language = "en" }: PFZLayerProps) {
  if (!visible) return null;
  const obj = data && typeof data === "object" ? (data as Record<string, unknown>) : {};
  const confidence = typeof obj.confidence === "string" ? obj.confidence : null;
  return (
    <div className="rounded border bg-white/95 p-2 text-sm shadow">
      <strong>{t(language, "pfzLayer")}</strong>
      <div>{t(language, "pfzDisclaimer")}</div>
      {confidence ? (
        <div className="text-xs text-gray-600">
          {t(language, "confidence")}: {confidence}
        </div>
      ) : null}
    </div>
  );
}
