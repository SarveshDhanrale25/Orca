import type { Language } from "@/lib/api";
import { t } from "@/lib/i18n";

type LayerToggleProps = {
  id: string;
  visible: boolean;
  onToggle: (id: string, visible: boolean) => void;
  label?: string;
  language?: Language;
};

export default function LayerToggle({
  id,
  visible,
  onToggle,
  label,
  language = "en",
}: LayerToggleProps) {
  const name = label ?? id;
  return (
    <button
      type="button"
      className="rounded border bg-white px-2 py-1 text-xs hover:bg-gray-50"
      onClick={() => onToggle(id, !visible)}
    >
      {t(language, visible ? "hideLayer" : "showLayer", { layer: name })}
    </button>
  );
}
