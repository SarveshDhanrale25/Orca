"use client";
import type { Language } from "@/lib/api";
import { LANGUAGES, t } from "@/lib/i18n";

export default function LanguageSwitcher({
  language,
  onChange,
}: {
  language: Language;
  onChange: (language: Language) => void;
}) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="text-gray-600">{t(language, "language")}</span>
      <select
        aria-label={t(language, "language")}
        className="rounded border bg-white px-2 py-1 text-sm"
        value={language}
        onChange={(e) => onChange(e.target.value as Language)}
      >
        {LANGUAGES.map((item) => (
          <option key={item.code} value={item.code}>
            {item.label}
          </option>
        ))}
      </select>
    </label>
  );
}
