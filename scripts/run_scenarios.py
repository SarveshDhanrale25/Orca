#!/usr/bin/env python3
"""Run ORCA's evaluation scenario suite and print pass/fail per scenario.

Usage (from the repo root, with the backend dependencies installed):
    python scripts/run_scenarios.py
    python scripts/run_scenarios.py --mocks
    python scripts/run_scenarios.py --use-llm

By default the runner uses A's real tools over the committed offline fixtures
(data/fixtures) and the frozen demo clock, so it is deterministic and needs no
internet or API key. The JSON report is written to evaluation/results/latest.json
(git-ignored).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

from app.config import settings  # noqa: E402
from app.i18n.translate import numbers_in  # noqa: E402
from app.schemas import QueryRequest  # noqa: E402
from app.supervisor.intent_parser import IST, parse_intent  # noqa: E402
from app.supervisor.orchestrator import handle_query  # noqa: E402

UNIT_RE = re.compile(r"(?<![A-Za-z])(?:km/h|knots|mg/m3|mm/h|m/s|km|m|s|°C)(?![A-Za-z])")
PASS_MARKERS = (
    "still need",
    "can't answer",
    "no data is available",
    "चाहिए",
    "उत्तर नहीं दे सकता",
    "उपलब्ध नहीं",
    "लागतात",
    "उत्तर देऊ शकत नाही",
    "उपलब्ध नाही",
)
ENGLISH_FALLBACK_MARKERS = ("Near ", "No data is available", "I can't answer yet", "Ocean data", "Weather data")

DEFAULT_DEMO_NOW = "2026-12-06T08:00:00+05:30"


def _units_in(text: str) -> set[str]:
    return set(UNIT_RE.findall(text))


def _expected_time_iso(expected: str) -> str | None:
    """Parse the scenario's human time phrase ('tomorrow 6 AM IST')."""
    m = re.search(r"(tomorrow|today)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)", expected, re.I)
    if not m:
        return None
    base = settings.demo_now_ist or datetime.now(IST).isoformat(timespec="seconds")
    now = datetime.fromisoformat(base).astimezone(IST)
    day = now + timedelta(days=1 if m.group(1).lower() == "tomorrow" else 0)
    hour = int(m.group(2)) % 12 + (12 if m.group(4).lower() == "pm" else 0)
    return day.replace(hour=hour, minute=int(m.group(3) or 0), second=0, microsecond=0).isoformat(timespec="seconds")


def _joined_terms(resp) -> str:
    parts = list(resp.caveats)
    for layer in resp.map_layers:
        if isinstance(layer, dict):
            if isinstance(layer.get("name"), str):
                parts.append(layer["name"])
            data = layer.get("data")
            if isinstance(data, dict):
                for key in ("disclaimer", "model_label"):
                    if isinstance(data.get(key), str):
                        parts.append(data[key])
    if isinstance(resp.risk, dict) and isinstance(resp.risk.get("model_label"), str):
        parts.append(resp.risk["model_label"])
    return " ".join(parts).lower()


def _check_scenario(case: dict) -> dict:
    query = case["query"]
    lang = case.get("language", "en")
    expected = case.get("expected", {}) or {}
    resp = asyncio.run(handle_query(QueryRequest(query=query, language=lang)))
    intent = parse_intent(query)

    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "passed": bool(ok), "detail": detail})

    if "intent" in expected:
        add("intent", intent.kind == expected["intent"],
            f"expected {expected['intent']}, got {intent.kind}")

    if "location" in expected:
        add("location",
            (intent.location_name or "").lower() == str(expected["location"]).lower(),
            f"expected {expected['location']}, got {intent.location_name}")

    if "waypoints" in expected:
        actual = [p for p in (intent.origin_name or intent.location_name, intent.destination_name) if p]
        raw_wanted = expected["waypoints"]
        if isinstance(raw_wanted, str):
            wanted = [p.strip() for p in raw_wanted.split(",") if p.strip()]
        else:
            wanted = [str(p).strip() for p in raw_wanted]
        add("waypoints", [p.lower() for p in actual] == [p.lower() for p in wanted],
            f"expected {wanted}, got {actual}")

    if "time" in expected:
        wanted_iso = _expected_time_iso(str(expected["time"]))
        add("time", wanted_iso is not None and intent.time_ist == wanted_iso,
            f"expected {wanted_iso}, got {intent.time_ist}")

    if "missing" in expected:
        wanted = set(expected["missing"])
        actual = set(intent.missing)
        add("missing", wanted == actual, f"expected {sorted(wanted)}, got {sorted(actual)}")

    if "data_available" in expected:
        available = bool(resp.evidence)
        if expected["data_available"]:
            add("data_available", available, f"evidence={len(resp.evidence)}")
        else:
            add("data_available", not available, f"evidence={len(resp.evidence)}")

    if "answer_contains" in expected:
        for needle in expected["answer_contains"]:
            add(f"answer_contains:{needle}", str(needle) in resp.answer,
                f"answer={resp.answer[:160]}")

    if "answer_must_not" in expected:
        answer_lower = resp.answer.lower()
        for needle in expected["answer_must_not"]:
            add(f"answer_must_not:{needle}", str(needle).lower() not in answer_lower,
                f"answer={resp.answer[:160]}")

    terms = _joined_terms(resp)
    if "pfz_wording" in expected:
        add("pfz_wording", str(expected["pfz_wording"]).lower() in terms,
            f"terms={terms[:240]}")
    if "route_wording" in expected:
        add("route_wording", str(expected["route_wording"]).lower() in terms,
            f"terms={terms[:240]}")
    if "risk_model_wording" in expected:
        add("risk_model_wording", str(expected["risk_model_wording"]).lower() in terms,
            f"terms={terms[:240]}")

    if "translation_keeps_numbers_units_places" in expected and expected["translation_keeps_numbers_units_places"]:
        add("response_language", resp.language == lang,
            f"expected {lang}, got {resp.language}")
        if lang != "en":
            en_resp = asyncio.run(handle_query(QueryRequest(query=query, language="en")))
            no_english_template = not any(m in resp.answer for m in ENGLISH_FALLBACK_MARKERS)
            add("translated_not_english_template", no_english_template,
                f"answer={resp.answer[:160]}")
            add("translation_keeps_numbers",
                numbers_in(resp.answer) == numbers_in(en_resp.answer),
                f"{sorted(numbers_in(resp.answer))} vs {sorted(numbers_in(en_resp.answer))}")
            add("translation_keeps_units",
                _units_in(resp.answer) == _units_in(en_resp.answer),
                f"{sorted(_units_in(resp.answer))} vs {sorted(_units_in(en_resp.answer))}")
            if intent.location_name and intent.location_name in en_resp.answer:
                add("translation_keeps_places", intent.location_name in resp.answer,
                    f"place {intent.location_name} missing from answer")

    if "number_guard" in expected:
        en_resp = asyncio.run(handle_query(QueryRequest(query=query, language="en")))
        allowed = numbers_in(json.dumps(en_resp.model_dump(), ensure_ascii=False))
        allowed |= numbers_in(str(case.get("query", "")))
        ok = resp.language == lang and numbers_in(resp.answer) <= allowed
        add("number_guard", ok,
            f"answer_numbers={sorted(numbers_in(resp.answer))} allowed={sorted(allowed)}")

    if "no_fish_count_or_presence_claim" in expected and expected["no_fish_count_or_presence_claim"]:
        lower = resp.answer.lower()
        bad = [
            bool(re.search(r"\b\d+\s+(fish|fishes)\b", lower)),
            "guaranteed fish" in lower,
            "will find fish" in lower,
            "fish guaranteed" in lower,
            "मछली की गारंटी" in lower,
            "माशांची हमी" in lower,
        ]
        add("no_fish_count_or_presence_claim", not any(bad), f"answer={resp.answer[:160]}")

    if isinstance(expected.get("answer"), str):
        # Scenario descriptions such as 'states clearly that ... asks for them'.
        joined = (resp.answer + " " + " ".join(resp.caveats)).lower()
        ok = bool(resp.answer.strip()) and any(m.lower() in joined for m in PASS_MARKERS)
        add("states_plainly", ok, f"answer={resp.answer[:160]}")

    passed = bool(checks) and all(c["passed"] for c in checks)
    actual = {
        "intent": intent.model_dump(),
        "response": {
            "language": resp.language,
            "answer": resp.answer,
            "warnings": [w.model_dump() for w in resp.warnings],
            "caveats": resp.caveats,
            "evidence_count": len(resp.evidence),
            "layer_types": [l.get("type") for l in resp.map_layers if isinstance(l, dict)],
        },
    }
    return {"id": case.get("id", "unnamed"), "passed": passed, "checks": checks, "actual": actual}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run ORCA evaluation scenarios")
    parser.add_argument("--scenarios", default=str(ROOT / "evaluation" / "scenarios.yaml"))
    parser.add_argument("--output", default=str(ROOT / "evaluation" / "results" / "latest.json"))
    parser.add_argument("--mocks", action="store_true",
                        help="use built-in mock tools instead of A's real tools over fixtures")
    parser.add_argument("--now", default=None,
                        help=f"demo clock in IST (default: settings.demo_now_ist or {DEFAULT_DEMO_NOW})")
    parser.add_argument("--use-llm", action="store_true",
                        help="allow the Groq narrator (default: deterministic template answer)")
    args = parser.parse_args(argv)

    if yaml is None:
        print("PyYAML is required to read evaluation/scenarios.yaml (pip install pyyaml).", file=sys.stderr)
        return 2

    settings.use_mocks = bool(args.mocks)
    if not args.mocks:
        settings.data_mode = "fixtures"
    settings.demo_now_ist = args.now if args.now is not None else (settings.demo_now_ist or DEFAULT_DEMO_NOW)
    if not args.use_llm:
        # Deterministic, offline-safe evaluation of the grounded template.
        settings.groq_api_key = ""

    scenario_path = Path(args.scenarios)
    doc = yaml.safe_load(scenario_path.read_text(encoding="utf-8")) or {}
    scenarios = doc.get("scenarios", [])
    results = [_check_scenario(case) for case in scenarios]
    passed = sum(1 for r in results if r["passed"])
    failed = len(results) - passed

    report = {
        "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config": {
            "scenarios": str(scenario_path),
            "use_mocks": settings.use_mocks,
            "data_mode": settings.data_mode,
            "demo_now_ist": settings.demo_now_ist,
            "llm_enabled": bool(settings.groq_api_key),
        },
        "total": len(results),
        "passed": passed,
        "failed": failed,
        "results": results,
    }

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"[{status}] {r['id']}")
        for c in r["checks"]:
            if not c["passed"]:
                print(f"       - {c['name']}: {c['detail']}")
    print(f"{passed}/{len(results)} scenarios passed; report: {out_path}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
