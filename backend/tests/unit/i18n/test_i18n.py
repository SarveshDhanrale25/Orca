"""B's multilingual layer: language detection, Hindi/Marathi intent parsing,
translated assembly (numbers/units/places intact) and speech adapters."""
from datetime import datetime, timezone

import pytest

from app.config import settings
from app.i18n import speech
from app.i18n.translate import (
    detect_language,
    format_human_time,
    missing_labels,
    numbers_in,
    tr,
)
from app.llm import tool_registry
from app.schemas import Intent
from app.supervisor import response_assembler as ra
from app.supervisor.intent_parser import parse_intent

NOW_UTC = datetime(2026, 12, 5, 2, 30, tzinfo=timezone.utc)   # 08:00 IST
T = "2026-12-06T06:00:00+05:30"


@pytest.fixture(autouse=True)
def use_mocks(monkeypatch):
    monkeypatch.setattr(settings, "use_mocks", True)


def test_detect_language():
    assert detect_language("Marine conditions near Mumbai tomorrow 6 AM") == "en"
    assert detect_language("मुंबई के पास अगली सुबह 6 बजे समुद्री स्थितियाँ क्या हैं?") == "hi"
    assert detect_language("मुंबई जवळ उद्या सकाळी 6 वाजता समुद्री परिस्थिती काय आहेत?") == "mr"


def test_hindi_intent_parsing():
    it = parse_intent("मुंबई के पास अगली सुबह 6 बजे समुद्री स्थितियाँ क्या हैं?", now=NOW_UTC)
    assert it.kind == "conditions"
    assert it.location_name == "Mumbai"
    assert it.time_ist == "2026-12-06T06:00:00+05:30"
    assert it.missing == []


def test_marathi_intent_parsing_and_missing_time():
    it = parse_intent("मुंबई जवळ उद्या सकाळी 6 वाजता समुद्री परिस्थिती काय आहेत?", now=NOW_UTC)
    assert it.kind == "conditions"
    assert it.location_name == "Mumbai"
    assert it.time_ist == "2026-12-06T06:00:00+05:30"

    missing = parse_intent("कोकीचे समुद्री परिस्थिती काय आहेत?", now=NOW_UTC)
    assert missing.kind == "conditions"
    assert missing.location_name == "Kochi"
    assert missing.missing == ["time"]


def test_no_place_means_unknown_kind():
    it = parse_intent("क्या जोखिम है?", now=NOW_UTC)
    assert it.kind == "unknown"
    assert set(it.missing) == {"location", "time"}

    en = parse_intent("What is the risk?", now=NOW_UTC)
    assert en.kind == "unknown"
    assert set(en.missing) == {"location", "time"}


def test_route_waypoints_and_devanagari_digits():
    route = parse_intent("Route from Mumbai to Goa tomorrow 6 AM", now=NOW_UTC)
    assert route.kind == "route"
    assert route.origin_name == "Mumbai" and route.destination_name == "Goa"
    assert route.time_ist == "2026-12-06T06:00:00+05:30"

    dev = parse_intent("मुंबई के पास कल सुबह ६ बजे लहरें", now=NOW_UTC)
    assert dev.time_ist == "2026-12-06T06:00:00+05:30"


def test_assemble_hindi_preserves_numbers_units_places():
    o = tool_registry.call_tool("get_ocean_conditions", lat=18.94, lon=72.83, time=T)
    w = tool_registry.call_tool("get_weather_hazards", lat=18.94, lon=72.83, time=T)
    intent = Intent(kind="conditions", location_name="Mumbai", lat=18.94, lon=72.83, time_ist=T)
    en = ra.assemble(intent, o, w, "en")
    hi = ra.assemble(intent, o, w, "hi")
    assert hi.language == "hi"
    assert "Mumbai" in hi.answer and "1.2 m" in hi.answer
    assert "18.0 km/h" in hi.answer and "9.7 knots" in hi.answer
    assert "Near " not in hi.answer
    assert numbers_in(hi.answer) == numbers_in(en.answer)
    assert any("proposed, requires validation" in c for c in hi.caveats)
    assert format_human_time(T) == "6 AM IST"


def test_assemble_marathi_required_wordings_and_translation_guard():
    o = tool_registry.call_tool("get_ocean_conditions", lat=18.94, lon=72.83, time=T)
    w = tool_registry.call_tool("get_weather_hazards", lat=18.94, lon=72.83, time=T)
    intent = Intent(kind="conditions", location_name="Mumbai", lat=18.94, lon=72.83, time_ist=T)
    mr = ra.assemble(
        intent, o, w, "mr",
        pfz={"cells": {"type": "FeatureCollection", "features": []}},
        route={"path": None},
    )
    assert mr.language == "mr"
    assert "Mumbai" in mr.answer and "1.2 m" in mr.answer
    joined = " ".join(mr.caveats)
    assert "suitability, not guarantee of fish presence" in joined
    assert "not a guaranteed safe route" in joined
    assert "proposed, requires validation" in joined


def test_insufficient_is_localised():
    intent = parse_intent("Marine conditions near Mumbai", now=NOW_UTC)
    en = ra.insufficient(intent, "en")
    hi = ra.insufficient(intent, "hi")
    mr = ra.insufficient(intent, "mr")
    assert "still need time" in en.answer
    assert "समय (time)" in hi.answer and "still need" not in hi.answer
    assert "वेळ (time)" in mr.answer
    assert missing_labels("en", ["location", "time"]) == "location, time"
    assert tr("xx", "caveat_no_query") == "No data was queried."


def test_speech_adapters_are_safe_without_key(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "")
    assert speech.speech_to_text_enabled() is False
    assert speech.text_to_speech_enabled() is False
    with pytest.raises(speech.SpeechError):
        import asyncio
        asyncio.run(speech.transcribe(b"audio"))
    with pytest.raises(speech.SpeechError):
        speech.synthesize("hello")
