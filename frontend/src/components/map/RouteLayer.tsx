import type { Language } from "@/lib/api";
import { t } from "@/lib/i18n";

type RouteLayerProps = {
  data?: unknown;
  visible?: boolean;
  language?: Language;
};

// Routes are "not a guaranteed safe route".
export default function RouteLayer({ data, visible = true, language = "en" }: RouteLayerProps) {
  if (!visible) return null;
  const obj = data && typeof data === "object" ? (data as Record<string, unknown>) : {};
  const distance = typeof obj.distance_km === "number" ? obj.distance_km : null;
  return (
    <div className="rounded border bg-white/95 p-2 text-sm shadow">
      <strong>{t(language, "routeLayer")}</strong>
      <div>{t(language, "routeDisclaimer")}</div>
      {distance !== null ? <div className="text-xs text-gray-600">{distance} km</div> : null}
    </div>
  );
}
