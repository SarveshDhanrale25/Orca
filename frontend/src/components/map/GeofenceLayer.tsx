import type { Language } from "@/lib/api";
import { t } from "@/lib/i18n";

type GeofenceLayerProps = {
  data?: unknown;
  visible?: boolean;
  language?: Language;
};

// Geofence overlays: restricted zones and EEZ.
export default function GeofenceLayer({ data, visible = true, language = "en" }: GeofenceLayerProps) {
  if (!visible) return null;
  const obj = data && typeof data === "object" ? (data as Record<string, unknown>) : {};
  const zones = Array.isArray(obj.geofences)
    ? obj.geofences.length
    : Array.isArray(obj.zones)
      ? obj.zones.length
      : null;
  return (
    <div className="rounded border bg-white/95 p-2 text-sm shadow">
      <strong>{t(language, "geofenceLayer")}</strong>
      <div>{t(language, "geofenceNote")}</div>
      {zones !== null ? <div className="text-xs text-gray-600">{zones}</div> : null}
    </div>
  );
}
