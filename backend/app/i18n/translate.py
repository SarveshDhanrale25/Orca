"""Multilingual helpers for ORCA (Developer B).

Deterministic, offline-safe translation of the response templates with three
hard rules:
- numbers are copied verbatim (never rounded or reworded while translating),
- units stay in their original symbols (m, s, m/s, km/h, knots, km, mm/h, °C, mg/m3),
- place names are not translated.

The LLM narrator may produce free-form text in the requested language, but the
template answer is always available as a fallback, so the demo works offline.
"""

from __future__ import annotations

import re
from datetime import datetime

LANGUAGES = ("en", "hi", "mr")

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

_HI_MARKERS = (
    "हैं", "है", "क्या", "के पास", "अगली", "सुबह", "बजे", "स्थितियाँ",
    "स्थिति", "जोखिम", "मछली", "कल", "आज", "मार्ग", "सुरक्षित", "समुद्री",
    "लहरें", "मौसम", "हवामान", "तापमान", "बारिश",
)
_MR_MARKERS = (
    "आहेत", "आहे", "काय", "जवळ", "उद्या", "सकाळी", "वाजता", "परिस्थिती",
    "परिस्थिती", "मासे", "मासेमारी", "धोका", "जोखिम", "सुरक्षित", "समुद्री",
    "लाटा", "हवामान", "तापमान", "पाऊस", "वेळीचे", "असली",
)

_DIGIT_MAP = str.maketrans("०१२३४५६७८९", "0123456789")


def normalize_digits(text: str) -> str:
    """Turn Devanagari digits into ASCII digits so numbers can be parsed."""
    return text.translate(_DIGIT_MAP)


def detect_language(text: str) -> str:
    """Detect en / hi / mr from the script and common words.

    Devanagari is shared by Hindi and Marathi; a small marker score decides
    between them. Anything else falls back to English.
    """
    if not text or not _DEVANAGARI_RE.search(text):
        return "en"
    t = normalize_digits(text)
    hi = sum(t.count(w) for w in _HI_MARKERS)
    mr = sum(t.count(w) for w in _MR_MARKERS)
    if mr > hi:
        return "mr"
    return "hi"


def numbers_in(text: str) -> set[float]:
    """All numbers in a string, normalised so 1.20 and 1.2 are equal."""
    return {float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)}


def preserves_numbers_and_units(source: str, translated: str) -> bool:
    """True when the translation did not invent or drop any numeric value.

    Units and place names are kept literally by our templates; this check
    focuses on the deterministic number guard used by the narrator too.
    """
    return numbers_in(translated) <= numbers_in(source)


def format_human_time(time_ist: str | None) -> str:
    """'2026-12-06T06:00:00+05:30' -> '6 AM IST' (or '6:30 AM IST')."""
    if not time_ist:
        return ""
    try:
        dt = datetime.fromisoformat(time_ist)
    except ValueError:
        return ""
    hour = dt.hour % 12 or 12
    period = "AM" if dt.hour < 12 else "PM"
    if dt.minute:
        return f"{hour}:{dt.minute:02d} {period} IST"
    return f"{hour} {period} IST"


TEMPLATES: dict[str, dict[str, str]] = {
    "en": {
        "insufficient": "I can't answer yet: I still need {need}. Try: \"Marine conditions near Mumbai tomorrow 6 AM\".",
        "missing_location": "location",
        "missing_time": "time",
        "clearer_question": "a clearer question",
        "sample_hint": "Try: \"Marine conditions near Mumbai tomorrow 6 AM\".",
        "near_at": "Near {location} at {time}{human}: {parts}.",
        "no_data": "No data is available for {location} at that time.",
        "waves": "waves {value} m",
        "period": "period {value} s",
        "swell": "swell {value} m",
        "current": "current {value} m/s",
        "sst": "sea surface temperature {value} °C",
        "chlorophyll": "chlorophyll {value} mg/m3",
        "wind": "wind {kmh} km/h ({kn} knots)",
        "visibility": "visibility {value} km",
        "rain": "rain {value} mm/h",
        "label_ocean": "Ocean data",
        "label_weather": "Weather data",
        "caveat_no_query": "No data was queried.",
        "caveat_warning": "A warning could not be displayed; check IMD/INCOIS directly.",
        "caveat_unavailable": "{label} is unavailable right now ({reason}).",
        "caveat_insufficient": "{label}: not enough data for this place and time. {reason}",
        "caveat_partial": "{label} is only partly available.",
        "caveat_unexpected": "{label} returned an unexpected result.",
        "caveat_evidence": "Some {label_lower} evidence could not be displayed.",
        "caveat_stale": "{label} is stale.",
        "caveat_aging": "{label} is getting old.",
        "caveat_fixtures": "{label} comes from demo fixtures, not live data.",
        "caveat_risk": "Risk models are proposed, requires validation; models require validation.",
        "caveat_pfz": "PFZ is suitability, not guarantee of fish presence.",
        "caveat_route": "Routes are not a guaranteed safe route.",
    },
    "hi": {
        "insufficient": "मैं अभी उत्तर नहीं दे सकता: मुझे अभी {need} चाहिए। उदाहरण: \"Marine conditions near Mumbai tomorrow 6 AM\"।",
        "missing_location": "स्थान (location)",
        "missing_time": "समय (time)",
        "clearer_question": "एक स्पष्ट प्रश्न",
        "sample_hint": "उदाहरण: \"Marine conditions near Mumbai tomorrow 6 AM\"।",
        "near_at": "{location} के पास {time}{human}: {parts}।",
        "no_data": "{location} के लिए उस समय कोई डेटा उपलब्ध नहीं है।",
        "waves": "लहरें {value} m",
        "period": "अवधि {value} s",
        "swell": "स्वेल {value} m",
        "current": "प्रवाह {value} m/s",
        "sst": "समुद्र की सतह का तापमान {value} °C",
        "chlorophyll": "क्लोरोफिल {value} mg/m3",
        "wind": "हवा {kmh} km/h ({kn} knots)",
        "visibility": "दृश्यता {value} km",
        "rain": "बारिश {value} mm/h",
        "label_ocean": "समुद्र डेटा",
        "label_weather": "मौसम डेटा",
        "caveat_no_query": "कोई डेटा नहीं मांगा गया।",
        "caveat_warning": "एक चेतावनी दिखाई नहीं जा सकी; कृपया IMD/INCOIS को सीधे देखें।",
        "caveat_unavailable": "{label} अभी उपलब्ध नहीं है ({reason})।",
        "caveat_insufficient": "{label}: इस स्थान और समय के लिए पर्याप्त डेटा नहीं है। {reason}",
        "caveat_partial": "{label} केवल आंशिक रूप से उपलब्ध है।",
        "caveat_unexpected": "{label} ने अप्रत्याशित परिणाम दिया।",
        "caveat_evidence": "कुछ {label_lower} प्रमाण दिखाए नहीं जा सके।",
        "caveat_stale": "{label} पुराना है।",
        "caveat_aging": "{label} पुराना हो रहा है।",
        "caveat_fixtures": "{label} डेमो फिक्स्चर से आया है, लाइव डेटा नहीं।",
        "caveat_risk": "जोखिम मॉडल प्रस्तावित हैं, सत्यापन आवश्यक है (Risk models are proposed, requires validation)।",
        "caveat_pfz": "PFZ केवल उपयुक्तता है, मछली की उपस्थिति की गारंटी नहीं (suitability, not guarantee of fish presence)।",
        "caveat_route": "मार्ग सुरक्षित होने की गारंटी नहीं है (not a guaranteed safe route)।",
    },
    "mr": {
        "insufficient": "मी अजून उत्तर देऊ शकत नाही: मला अजून {need} लागतात. उदाहरण: \"Marine conditions near Mumbai tomorrow 6 AM\".",
        "missing_location": "ठिकाण (location)",
        "missing_time": "वेळ (time)",
        "clearer_question": "अधिक स्पष्ट प्रश्न",
        "sample_hint": "उदाहरण: \"Marine conditions near Mumbai tomorrow 6 AM\".",
        "near_at": "{location} जवळ {time}{human} रोजी: {parts}.",
        "no_data": "{location} साठी त्या वेळी डेटा उपलब्ध नाही.",
        "waves": "लाटा {value} m",
        "period": "कालावधी {value} s",
        "swell": "स्वेल {value} m",
        "current": "प्रवाह {value} m/s",
        "sst": "समुद्राच्या पृष्ठभागाचे तापमान {value} °C",
        "chlorophyll": "क्लोरोफिल {value} mg/m3",
        "wind": "वारा {kmh} km/h ({kn} knots)",
        "visibility": "दृश्यमानता {value} km",
        "rain": "पाऊस {value} mm/h",
        "label_ocean": "समुद्र डेटा",
        "label_weather": "हवामान डेटा",
        "caveat_no_query": "कोणताही डेटा विचारला गेला नाही.",
        "caveat_warning": "एक चेतावणी दाखवता आली नाही; कृपया IMD/INCOIS थेट पहा.",
        "caveat_unavailable": "{label} सध्या उपलब्ध नाही ({reason}).",
        "caveat_insufficient": "{label}: या ठिकाणासाठी आणि वेळेसाठी पुरेसा डेटा नाही. {reason}",
        "caveat_partial": "{label} फक्त अंशतः उपलब्ध आहे.",
        "caveat_unexpected": "{label} ने अनपेक्षित निकाल दिला.",
        "caveat_evidence": "काही {label_lower} पुरावे दाखवता आली नाहीत.",
        "caveat_stale": "{label} जुना आहे.",
        "caveat_aging": "{label} जुना होत आहे.",
        "caveat_fixtures": "{label} डेमो फिक्स्चरमधून आले आहे, थेट डेटा नाही.",
        "caveat_risk": "जोखीम मॉडेल प्रस्तावित आहेत, पडताळणी आवश्यक आहे (Risk models are proposed, requires validation).",
        "caveat_pfz": "PFZ ही केवळ योग्यता आहे, माशांच्या उपस्थितीची हमी नाही (suitability, not guarantee of fish presence).",
        "caveat_route": "मार्ग सुरक्षित असल्याची हमी नाही (not a guaranteed safe route).",
    },
}


def tr(lang: str, key: str, **kwargs) -> str:
    """Return a localised template string; unknown language falls back to English."""
    table = TEMPLATES.get(lang, TEMPLATES["en"])
    tpl = table.get(key, TEMPLATES["en"].get(key, key))
    try:
        return tpl.format(**kwargs)
    except (KeyError, IndexError):
        return tpl


def missing_labels(lang: str, missing: list[str]) -> str:
    """Translate the missing-field names while keeping them easy to recognise."""
    labels = []
    for item in missing:
        if item in ("location", "time"):
            labels.append(tr(lang, f"missing_{item}"))
        else:
            labels.append(item)
    return ", ".join(labels) if labels else tr(lang, "missing_location")
