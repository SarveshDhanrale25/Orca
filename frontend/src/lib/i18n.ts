import type { Language } from "./api";
import en from "@/locales/en.json";
import hi from "@/locales/hi.json";
import mr from "@/locales/mr.json";

const LOCALES: Record<Language, Record<string, string>> = {
  en: en as Record<string, string>,
  hi: hi as Record<string, string>,
  mr: mr as Record<string, string>,
};

export const LANGUAGES: { code: Language; label: string }[] = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिंदी" },
  { code: "mr", label: "मराठी" },
];

/** Look up a UI string, falling back to English and then the key itself. */
export function t(
  lang: Language,
  key: string,
  vars?: Record<string, string | number>,
): string {
  const raw = LOCALES[lang]?.[key] ?? LOCALES.en[key] ?? key;
  if (!vars) return raw;
  return raw.replace(/\{(\w+)\}/g, (_, name: string) =>
    name in vars ? String(vars[name]) : `{${name}}`,
  );
}

const DEVANAGARI = /[\u0900-\u097F]/;
const MARATHI_MARKERS = [
  "आहेत", "आहे", "काय", "जवळ", "उद्या", "सकाळी", "वाजता",
  "परिस्थिती", "मासे", "मासेमारी", "धोका", "जोखीम", "सुरक्षित",
  "लाटा", "हवामान", "तापमान", "पाऊस",
];
const HINDI_MARKERS = [
  "हैं", "है", "क्या", "के पास", "अगली", "सुबह", "बजे",
  "स्थितियाँ", "स्थिति", "जोखिम", "मछली", "कल", "आज", "मार्ग",
  "सुरक्षित", "लहरें", "मौसम", "हवामान", "तापमान", "बारिश",
];

/** Detect the language of a typed/spoken query so the UI can switch with it. */
export function detectLanguage(text: string): Language {
  if (!text || !DEVANAGARI.test(text)) return "en";
  const hi = HINDI_MARKERS.reduce((n, w) => n + (text.includes(w) ? 1 : 0), 0);
  const mr = MARATHI_MARKERS.reduce((n, w) => n + (text.includes(w) ? 1 : 0), 0);
  return mr > hi ? "mr" : "hi";
}
