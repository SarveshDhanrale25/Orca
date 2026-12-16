"""Official warnings from the NDMA SACHET CAP feed (it republishes IMD, INCOIS and state alerts).
Design: scripts/refresh_data.py downloads new alerts into data/processed/warnings/alerts.json;
this module only reads that file. It never claims "no warnings" unless the list is fresh AND the feed was alive."""
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from app.catalog.source_registry import REGION_KEYWORDS
from app.config import settings
from app.connectors.base_connector import build_evidence
from app.processing.normaliser import IST, ist_iso, to_ist

_CAP = "{urn:oasis:names:tc:emergency:cap:1.2}"
_URL_RE = re.compile(r"https://sachet\.ndma\.gov\.in/cap_public_website/FetchXMLFile\?identifier=\d+")
_SEVERITY = {"minor": "advisory", "moderate": "watch", "severe": "warning", "extreme": "severe_warning"}
_CACHE: dict = {}


# ---------- parsing (used by the refresh script and by tests) ----------

def extract_alert_urls(feed_text: str) -> list[str]:
    """Works on the RSS XML and on the HTML page the feed address sometimes returns. Order kept, no duplicates."""
    return list(dict.fromkeys(_URL_RE.findall(feed_text)))


def _t(el, tag):
    node = el.find(_CAP + tag) if el is not None else None
    return (node.text or "").strip() if node is not None and node.text else ""


def _iso(text: str) -> str | None:
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text)
        return ist_iso(dt) if dt.tzinfo else None        # a time without an offset cannot be trusted
    except ValueError:
        return None


def parse_cap(xml_text: str, source_url: str | None = None) -> dict | None:
    """One CAP 1.2 alert -> a plain dict. None if it is not usable (bad XML, no expiry time)."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    info = root.find(_CAP + "info")
    if info is None:
        return None
    area = info.find(_CAP + "area")
    expires = _iso(_t(info, "expires"))
    sent = _iso(_t(root, "sent"))
    if not expires or not sent:
        return None
    return {
        "identifier": _t(root, "identifier"), "sender": _t(root, "sender"), "sent": sent,
        "status": _t(root, "status"), "msg_type": _t(root, "msgType"),
        "references": [tok.split(",")[1] for tok in _t(root, "references").split() if tok.count(",") >= 2],
        "event": _t(info, "event"), "severity": _t(info, "severity"), "urgency": _t(info, "urgency"),
        "certainty": _t(info, "certainty"),
        "effective": _iso(_t(info, "effective")) or _iso(_t(info, "onset")) or sent,
        "expires": expires, "headline": _t(info, "headline"), "description": _t(info, "description"),
        "instruction": _t(info, "instruction"), "area_desc": _t(area, "areaDesc"), "source_url": source_url,
    }


def region_terms(alert: dict) -> list[str]:
    text = " ".join([alert.get("area_desc", ""), alert.get("headline", ""), alert.get("description", "")]).lower()
    return [k for k in REGION_KEYWORDS if re.search(rf"\b{re.escape(k)}\b", text)]


def issuer_of(sender: str) -> str:
    s = sender.upper()
    return "IMD" if "IMD" in s else ("INCOIS" if "INCOIS" in s else "other_official")


# ---------- reading the downloaded file ----------

@dataclass
class WarningsResult:
    checked: bool = False                           # True only if absence of alerts is meaningful
    alerts: list = field(default_factory=list)      # contract OfficialWarning dicts (evidence_ids filled by the tool)
    evidence: dict | None = None
    notes: list = field(default_factory=list)


def _load(path: Path) -> dict:
    key = (str(path), path.stat().st_mtime_ns)
    if key not in _CACHE:
        _CACHE[key] = json.loads(path.read_text(encoding="utf-8"))
    return _CACHE[key]


class SachetConnector:
    def locate(self) -> tuple[Path, bool] | None:
        cache = settings.data_dir / "processed" / "warnings" / "alerts.json"
        fixture = settings.data_dir / "fixtures" / "warnings" / "alerts.json"
        if settings.data_mode in ("auto", "live") and cache.exists():
            return cache, False
        if settings.data_mode in ("auto", "fixtures") and fixture.exists():
            return fixture, True
        return None

    def sample(self, lat: float, lon: float, when, now=None) -> WarningsResult:
        out = WarningsResult()
        found = self.locate()
        if found is None:
            out.notes.append("Official warnings have not been downloaded yet (run scripts/refresh_data.py).")
            return out
        path, is_fixture = found
        data = _load(path)
        fetched = to_ist(datetime.fromisoformat(data["fetched_at_ist"]))
        age_h = ((now or datetime.now(IST)) - fetched).total_seconds() / 3600
        newest = data.get("newest_alert_sent")
        alive = bool(newest) and (fetched - datetime.fromisoformat(newest)) <= timedelta(days=settings.warnings_feed_alive_days)

        # cancelled alerts, non-actual alerts, and alerts not active at the requested time are dropped
        raw = data.get("alerts", [])
        cancelled = {ref for a in raw if a.get("msg_type") == "Cancel" for ref in a.get("references", [])}
        relevant = []
        for a in raw:
            if a.get("status") != "Actual" or a.get("msg_type") == "Cancel" or a["identifier"] in cancelled:
                continue
            if not (datetime.fromisoformat(a["effective"]) <= when <= datetime.fromisoformat(a["expires"])):
                continue
            terms = region_terms(a)
            if terms:
                relevant.append((a, terms))

        stale = (not is_fixture) and age_h > settings.warnings_stale_hours
        out.checked = alive and not stale
        if not alive:
            out.notes.append("The alert feed shows no recent items, so the absence of warnings cannot be confirmed.")
        if stale:
            out.notes.append(f"The warning list was last downloaded {age_h:.0f} h ago, so it may be out of date.")

        ev_id = f"ev_sachet_{fetched:%Y%m%d%H%M}"
        for a, terms in relevant:
            out.alerts.append({
                "warning_id": a["identifier"], "issuer": issuer_of(a["sender"]),
                "category": (a["event"] or "alert").lower(),
                "severity": _SEVERITY.get(a["severity"].lower(), "advisory"),
                "headline": a["headline"], "area_text": a["area_desc"] or None,
                "valid_from": a["effective"], "valid_to": a["expires"], "url": a.get("source_url"),
                "evidence_ids": [ev_id]})
        out.evidence = build_evidence(
            ev_id=ev_id, source_id="sachet_ndma", dataset_id="SACHET CAP alert feed", url=data.get("feed_url"),
            data_kind="official_warning", variables=["active_warnings"], lat=lat, lon=lon, valid_at=when,
            fetched_at=fetched, resolution_km=None, is_fixture=is_fixture, snapped_km=None, snapped=False,
            time_offset_min=0, step_min=60, now=now, static=False,
            fresh_hours=settings.warnings_fresh_hours, stale_hours=settings.warnings_stale_hours,
            confidence="medium" if out.checked else "low",
            warnings=out.notes[:],
            reason=(f"{len(raw)} alert(s) in the downloaded list, {len(relevant)} active and relevant to the "
                    "Maharashtra-Goa coast by place name; alert areas are matched by text, not by map polygon."))
        return out
