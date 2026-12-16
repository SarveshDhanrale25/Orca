"use client";
import { useEffect, useRef, useState } from "react";
import type { Language } from "@/lib/api";
import { t } from "@/lib/i18n";

type RecognitionResultLike = { 0?: { transcript?: string } };
type RecognitionEventLike = { results: ArrayLike<RecognitionResultLike> };
type SpeechRecognitionLike = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: RecognitionEventLike) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};
type SpeechWindow = Window & {
  SpeechRecognition?: new () => SpeechRecognitionLike;
  webkitSpeechRecognition?: new () => SpeechRecognitionLike;
};

const LANG_TAGS: Record<Language, string> = {
  en: "en-IN",
  hi: "hi-IN",
  mr: "mr-IN",
};

export default function VoiceButton({
  language,
  onTranscript,
}: {
  language: Language;
  onTranscript: (text: string) => void;
}) {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [error, setError] = useState(false);
  const recRef = useRef<SpeechRecognitionLike | null>(null);

  useEffect(() => {
    const w = window as SpeechWindow;
    setSupported(Boolean(w.SpeechRecognition || w.webkitSpeechRecognition));
    return () => {
      try {
        recRef.current?.stop();
      } catch {
        // already stopped
      }
    };
  }, []);

  function toggle() {
    if (listening) {
      recRef.current?.stop();
      return;
    }
    const w = window as SpeechWindow;
    const Recognition = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Recognition) return;
    setError(false);
    const rec = new Recognition();
    rec.lang = LANG_TAGS[language];
    rec.continuous = false;
    rec.interimResults = false;
    rec.onresult = (event) => {
      const last = event.results[event.results.length - 1];
      const transcript = last?.[0]?.transcript ?? "";
      if (transcript.trim()) {
        onTranscript(transcript.trim());
      }
    };
    rec.onerror = () => {
      setError(true);
      setListening(false);
    };
    rec.onend = () => {
      setListening(false);
      recRef.current = null;
    };
    recRef.current = rec;
    setListening(true);
    try {
      rec.start();
    } catch {
      setListening(false);
      setError(true);
    }
  }

  const title = !supported
    ? t(language, "voiceUnsupported")
    : listening
      ? t(language, "voiceListening")
      : t(language, "voiceSpeak");

  return (
    <button
      type="button"
      aria-label={title}
      title={title}
      aria-pressed={listening}
      disabled={!supported}
      onClick={toggle}
      className={`rounded border px-3 text-sm transition ${
        listening ? "border-red-300 bg-red-50 text-red-700" : "bg-white hover:bg-gray-50"
      } disabled:cursor-not-allowed disabled:opacity-40`}
    >
      {listening
        ? t(language, "voiceStop")
        : error
          ? t(language, "voiceError")
          : t(language, "voiceSpeak")}
    </button>
  );
}
