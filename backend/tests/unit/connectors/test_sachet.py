import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.connectors import sachet_connector as sc
from app.fixture_clock import fixture_iso, snapshot_alert_count, snapshot_fetched_at_ist
from app.processing.normaliser import parse_ist
from conftest import alert, make_warnings

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts"))
import refresh_data as rd       # noqa: E402

ROOT = Path(__file__).resolve().parents[4]
REAL = (Path(__file__).resolve().parents[2] / "data" / "sachet_himachal_avalanche.xml").read_text(encoding="utf-8")
CURATED = ROOT / "data" / "fixtures" / "warnings" / "curated.json"
BULLETIN_TXT = Path(__file__).resolve().parents[2] / "data" / "imd_fisherman_2026-12-25.txt"
MAUSAM_TXT = Path(__file__).resolve().parents[2] / "data" / "imd_fisherman_2026-09-09_mausam.txt"
# C4: fixture/scenario test clocks derive from evaluation/fixture_clock.yaml.
WHEN = parse_ist(fixture_iso(1, 6))
IST = timezone(timedelta(hours=5, minutes=30))
NOW = parse_ist(fixture_iso(0, 12))


def test_real_cap_alert_is_parsed():
    a = sc.parse_cap(REAL, "https://example/x")
    assert a["identifier"] == "IN-1796546657521014_14" and a["sender"] == "Himachal-Pradesh-SDMA"
    assert a["event"] == "Avalanche" and a["severity"] == "Minor" and a["status"] == "Actual"
    assert a["effective"] == "2026-12-06T17:30:00+05:30" and a["expires"] == "2026-12-07T17:30:00+05:30"
    assert a["references"] == ["IN-1796546657521014_102"] and a["area_desc"] == "4 districts of Himachal Pradesh"
    assert sc.region_terms(a) == []                              # Himachal is not our coast


def test_broken_or_untimed_alerts_are_rejected():
    assert sc.parse_cap("<not xml") is None
    assert sc.parse_cap(REAL.replace("<cap:expires>2026-12-07T17:30:00+05:30</cap:expires>", "")) is None
    assert sc.parse_cap(REAL.replace("2026-12-07T17:30:00+05:30", "2026-12-07T17:30:00")) is None   # no offset


def test_region_terms_and_issuer():
    a = alert(area="Off Goa coast and north Arabian Sea", headline="Rough seas")
    assert set(sc.region_terms(a)) == {"goa", "arabian sea"}
    assert sc.issuer_of("IMD-Mumbai") == "IMD" and sc.issuer_of("INCOIS-Hyderabad") == "INCOIS" and sc.issuer_of("Goa-SDMA") == "other_official"


def test_feed_links_are_found_in_html_and_xml():
    html = '<a href="https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=111">x</a><a href="https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=222">y</a>'
    xml = "<item><link>https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=111</link></item>" * 2
    assert [u[-3:] for u in sc.extract_alert_urls(html)] == ["111", "222"] and len(sc.extract_alert_urls(xml)) == 1


def _sample(data_dir, alerts, **kw):
    make_warnings(data_dir / "fixtures" / "warnings", alerts, **kw)
    return sc.SachetConnector().sample(18.9, 72.8, WHEN, now=NOW)


def test_relevant_active_alert_is_returned_with_contract_fields(data_dir):
    r = _sample(data_dir, [alert(), alert("IN-2_2", sender="Punjab-SDMA", event="Dense Fog", area="Barnala, Ludhiana of Punjab", headline="Dense fog")])
    assert r.checked and len(r.alerts) == 1
    w = r.alerts[0]
    assert w["issuer"] == "IMD" and w["severity"] == "watch" and w["category"] == "high waves"
    assert w["valid_from"] == fixture_iso(0, 8) and w["evidence_ids"] == [r.evidence["evidence_id"]]
    assert r.evidence["source"]["source_id"] == "sachet_ndma" and r.evidence["is_fixture"] is True


def test_expired_future_cancelled_and_test_alerts_are_not_shown(data_dir):
    alerts = [alert("IN-1_1", expires=fixture_iso(1, 0)),                                 # already expired at WHEN
              alert("IN-2_2", effective=fixture_iso(3, 0), expires=fixture_iso(4, 0)),
              alert("IN-3_3"), alert("IN-4_4", msg_type="Cancel", references=["IN-3_3"]),   # 3 is cancelled by 4
              alert("IN-5_5", status="Exercise")]
    assert _sample(data_dir, alerts).alerts == []


@pytest.mark.parametrize("sev,expected", [("Minor", "advisory"), ("Moderate", "watch"), ("Severe", "warning"), ("Extreme", "severe_warning"), ("Unknown", "advisory")])
def test_severity_mapping(data_dir, sev, expected):
    assert _sample(data_dir, [alert(severity=sev)]).alerts[0]["severity"] == expected


def test_dead_feed_means_absence_is_not_confirmed(data_dir):
    r = _sample(data_dir, [], newest=None)
    assert not r.checked and any("no recent items" in n for n in r.notes) and r.evidence["confidence"] == "low"
    old = _sample(data_dir, [alert(sent=fixture_iso(-16, 9))], newest=fixture_iso(-16, 9))
    assert not old.checked


def test_old_download_is_flagged_for_live_cache(data_dir):
    make_warnings(data_dir / "processed" / "warnings", [alert()], fetched=fixture_iso(-1, 10))   # 26 h old at NOW
    r = sc.SachetConnector().sample(18.9, 72.8, WHEN, now=NOW)
    assert not r.checked and r.evidence["freshness"]["status"] == "stale" and r.evidence["is_fixture"] is False


def test_missing_file_is_reported(tmp_path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    r = sc.SachetConnector().sample(18.9, 72.8, WHEN, now=NOW)
    assert not r.checked and r.evidence is None and "not been downloaded" in r.notes[0]


# ---------- refresh script: incremental download ----------

def test_refresh_fetches_only_new_alerts_and_drops_old_ones():
    feed = ('<a href="https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=1796546657521014">a</a>'
            '<a href="https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=999">b</a>')
    calls = []
    def fetch(url):
        calls.append(url)
        if url.endswith("999"):
            raise OSError("boom")                              # one broken alert must not stop the rest
        return REAL
    now = datetime(2026, 12, 7, 6, 0, tzinfo=timezone.utc)
    first = rd.update_warnings(None, feed, fetch, now)
    assert len(first["alerts"]) == 1 and first["items_seen"] == 2 and first["newest_alert_sent"] == "2026-12-06T15:07:37+05:30"
    calls.clear()
    second = rd.update_warnings(first, feed, lambda u: (calls.append(u), REAL)[1], now)
    assert calls == [feed.split('href="')[2].split('"')[0]]       # only the previously failed one is retried
    later = rd.update_warnings(first, "", fetch, datetime(2026, 12, 20, tzinfo=timezone.utc))
    assert later["alerts"] == []                                  # expired more than 7 days ago


# ---------- T6: official IMD fishermen bulletin (curated) ----------

DAY2 = parse_ist("2026-12-26T12:00:00+05:30")
DEC26_NOW = datetime(2026, 12, 26, 12, 0, tzinfo=IST)


def _copy_curated(data_dir, mutate=None):
    src = json.loads(CURATED.read_text(encoding="utf-8"))
    if mutate:
        mutate(src)
    dst = data_dir / "fixtures" / "warnings" / "curated.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(src), encoding="utf-8")


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def test_curated_bulletin_is_grounded_in_the_real_extracted_text():
    text = _flat(BULLETIN_TXT.read_text(encoding="utf-8"))
    for phrase in (
        "Friday, 25 December 2026 Time of Issue: 2100 HRS IST",
        "FISHERMEN WARNING FOR MAHARASHTRA- GOA COAST",
        "Valid For Next Five Days From 25-Dec-2026 to 29-Dec-2026",
        "Warning for coastal areas for North Maharashtra coast (upto 75km from the coast) :- Nil.",
        "Warning for coastal areas for South Maharashtra-Goa coast (upto 75km from the coast) :- Nil.",
        "High Wave / Swell Surge Warning from INCOIS :- North Maharashtra: Nil. South Maharashtra: Nil. Goa: Nil.",
        "Port Warning for North Maharashtra coast :- Nil.",
        "NEXT BULLETIN WILL BE ISSUED AT 0530 HOURS IST OF 26/12/2026",
    ):
        assert phrase in text
    data = json.loads(CURATED.read_text(encoding="utf-8"))
    assert data["source"] == "IMD Mumbai fishermen warning bulletin"
    assert data["verified_by"] == "manual from official PDF"
    assert data["bulletin"]["issue_time_ist"] == "2026-12-25T21:00:00+05:30"
    assert data["bulletin"]["coastal_warnings"] == {
        "north_maharashtra_upto_75km": "Nil", "south_maharashtra_goa_upto_75km": "Nil"}
    assert len(data["alerts"]) == 5
    for a in data["alerts"]:
        assert a["source"] == "IMD Mumbai fishermen warning bulletin"
        assert a["verified_by"] == "manual from official PDF" and a["source_url"].endswith(".pdf")
        assert a["effective"].endswith("+05:30") and a["expires"].endswith("+05:30")
        assert _flat(a["description"]) in text and _flat(a["instruction"]) in text
        assert a["description"].startswith("Squally wind with wind speed 45 kmph to 55 kmph gusting to 65 kmph")
    # The stale Mausam PDF (9 Sep 2026) was checked first but is not the current bulletin.
    stale = _flat(MAUSAM_TXT.read_text(encoding="utf-8"))
    assert "09-Sep-2026 to 13-Sep-2026" in stale and "25-Dec-2026" not in stale
    assert data["bulletin"]["mausam_endpoint_check"]["http_status"] == 200
    assert "stale 9 September 2026" in data["bulletin"]["mausam_endpoint_check"]["decision"]


def test_curated_alert_active_inside_its_day_and_absent_outside(data_dir):
    make_warnings(data_dir / "fixtures" / "warnings", [])
    _copy_curated(data_dir)
    conn = sc.SachetConnector()
    r = conn.sample(18.9, 72.8, DAY2, now=DEC26_NOW)
    assert [a["warning_id"] for a in r.alerts] == ["IMD-FISHERMAN-20261225-D2"]
    w = r.alerts[0]
    assert w["issuer"] == "IMD" and w["category"] == "strong wind" and w["severity"] == "watch"
    assert w["valid_from"] == "2026-12-26T00:00:00+05:30" and w["valid_to"] == "2026-12-26T23:59:59+05:30"
    assert len(r.extra_evidence) == 1
    ev = r.extra_evidence[0]
    assert ev["source"]["source_id"] == "imd" and ev["is_fixture"] is True
    assert ev["confidence"] == "medium" and ev["freshness"]["status"] == "unknown"
    assert w["evidence_ids"] == [ev["evidence_id"]]
    # outside the bulletin validity: nothing is claimed
    before = conn.sample(18.9, 72.8, parse_ist("2026-12-25T20:00:00+05:30"), now=DEC26_NOW)
    after = conn.sample(18.9, 72.8, parse_ist("2026-12-30T00:00:00+05:30"), now=DEC26_NOW)
    assert before.alerts == [] and before.extra_evidence == []
    assert after.alerts == [] and after.extra_evidence == []
    # Day 2 has expired on Day 3; only the Day 3 alert is active
    day3 = conn.sample(18.9, 72.8, parse_ist("2026-12-27T06:00:00+05:30"), now=DEC26_NOW)
    assert [a["warning_id"] for a in day3.alerts] == ["IMD-FISHERMAN-20261225-D3"]


@pytest.mark.parametrize("sev,expected", [("Minor", "advisory"), ("Moderate", "watch"),
                                          ("Severe", "warning"), ("Extreme", "severe_warning")])
def test_curated_severity_uses_the_same_mapping(data_dir, sev, expected):
    make_warnings(data_dir / "fixtures" / "warnings", [])
    _copy_curated(data_dir, lambda d: [a.update(severity=sev) for a in d["alerts"]])
    r = sc.SachetConnector().sample(18.9, 72.8, DAY2, now=DEC26_NOW)
    assert r.alerts[0]["severity"] == expected


def test_curated_sampling_is_deterministic(data_dir):
    make_warnings(data_dir / "fixtures" / "warnings", [])
    _copy_curated(data_dir)
    conn = sc.SachetConnector()
    first = conn.sample(18.9, 72.8, DAY2, now=DEC26_NOW)
    second = conn.sample(18.9, 72.8, DAY2, now=DEC26_NOW)
    assert first.alerts == second.alerts and first.extra_evidence == second.extra_evidence


def test_curated_alerts_merge_with_sachet_and_keep_priority(data_dir):
    make_warnings(data_dir / "fixtures" / "warnings",
                  [alert(identifier="IN-20261226_1", effective="2026-12-26T00:00:00+05:30",
                         expires="2026-12-27T00:00:00+05:30", sent="2026-12-26T09:00:00+05:30")],
                  fetched="2026-12-26T10:00:00+05:30")
    _copy_curated(data_dir)
    r = sc.SachetConnector().sample(18.9, 72.8, DAY2, now=DEC26_NOW)
    assert [a["warning_id"] for a in r.alerts] == ["IMD-FISHERMAN-20261225-D2", "IN-20261226_1"]
    assert r.checked is True and len(r.extra_evidence) == 1 and r.evidence is not None
    ids = {e["evidence_id"] for e in [r.evidence, *r.extra_evidence]}
    assert all(set(a["evidence_ids"]) <= ids for a in r.alerts)
    assert r.extra_evidence[0]["is_fixture"] is True and r.evidence["is_fixture"] is True


def test_curated_cancel_reference_and_malformed_alert_are_handled(data_dir):
    make_warnings(data_dir / "fixtures" / "warnings", [])

    def mutate(d):
        d["alerts"].append({"identifier": "broken-alert", "status": "Actual"})   # missing fields
        d["alerts"].append({"identifier": "IMD-CANCEL-1", "sender": "IMD-Mumbai", "sent": d["bulletin"]["issue_time_ist"],
                            "status": "Actual", "msg_type": "Cancel", "references": ["IMD-FISHERMAN-20261225-D2"],
                            "event": "Strong Wind", "severity": "Moderate", "effective": "2026-12-26T00:00:00+05:30",
                            "expires": "2026-12-26T23:59:59+05:30", "headline": "cancel", "area_desc": "Goa"})
    _copy_curated(data_dir, mutate)
    r = sc.SachetConnector().sample(18.9, 72.8, DAY2, now=DEC26_NOW)
    assert r.alerts == []                                   # D2 was cancelled; broken alert skipped
    assert any("malformed alert" in n for n in r.notes)


def test_malformed_curated_file_is_disclosed_and_sachet_still_works(data_dir):
    make_warnings(data_dir / "fixtures" / "warnings", [alert()])
    (data_dir / "fixtures" / "warnings" / "curated.json").write_text("{not json", encoding="utf-8")
    r = sc.SachetConnector().sample(18.9, 72.8, WHEN, now=NOW)
    assert len(r.alerts) == 1 and r.alerts[0]["warning_id"] == "IN-1_1"      # SACHET unaffected
    assert r.extra_evidence == []
    assert any("Curated IMD fishermen bulletin could not be read" in n for n in r.notes)


# ---------- T6 hardening: SACHET fetch / feed edge cases ----------

def test_update_warnings_handles_html_feed_empty_feed_malformed_item_and_no_expiry():
    feed = ('<html><body><a href="https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=1">html not xml</a>'
            '<a href="https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=2">malformed</a>'
            '<a href="https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=3">no expiry</a>'
            '<a href="https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=4">good</a></body></html>')
    responses = {
        "1": "<html>the alert endpoint returned a web page, not CAP XML</html>",
        "2": "<cap:alert>broken",
        "3": REAL.replace("<cap:expires>2026-12-07T17:30:00+05:30</cap:expires>", ""),
        "4": REAL,
    }
    fetched = []
    def fetch(url):
        fetched.append(url[-1])
        return responses[url[-1]]
    now = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    out = rd.update_warnings(None, feed, fetch, now)
    assert fetched == ["1", "2", "3", "4"] and out["items_seen"] == 4
    assert len(out["alerts"]) == 1 and out["alerts"][0]["identifier"] == "IN-1796546657521014_14"
    assert out["newest_alert_sent"] == "2026-12-06T15:07:37+05:30"
    # empty feed: no crash, no fabricated alert, newest stays None
    empty = rd.update_warnings(None, "", lambda u: (_ for _ in ()).throw(AssertionError("must not fetch")), now)
    assert empty["items_seen"] == 0 and empty["alerts"] == [] and empty["newest_alert_sent"] is None


def test_refresh_warnings_accepts_html_feed_and_writes_atomically(tmp_path, monkeypatch):
    html = ('<html><body><a href="https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=14">'
            'LIVE CAP FEED HTML</a></body></html>')
    calls = []
    real_not_expired = REAL.replace("2026-12-07T17:30:00+05:30", "2099-12-07T17:30:00+05:30")
    def fake_get(url):
        calls.append(url)
        return html if "rss_india.xml" in url else real_not_expired
    monkeypatch.setattr(rd, "_http_get", fake_get)
    assert rd.refresh_warnings(tmp_path) is True
    saved = json.loads((tmp_path / "alerts.json").read_text(encoding="utf-8"))
    assert len(saved["alerts"]) == 1 and saved["items_seen"] == 1
    assert not (tmp_path / "alerts.json.tmp").exists()


def test_fixture_snapshot_matches_clock_manifest_and_none_for_our_coast():
    snap = json.loads((ROOT / "data" / "fixtures" / "warnings" / "alerts.json").read_text(encoding="utf-8"))
    # C4: refreshed snapshot expectations come from evaluation/fixture_clock.yaml.
    assert snap["fetched_at_ist"] == snapshot_fetched_at_ist()
    assert len(snap["alerts"]) == snapshot_alert_count()
    assert sum(1 for a in snap["alerts"] if sc.region_terms(a)) == 0
    assert {a["severity"] for a in snap["alerts"]} == {"Minor", "Moderate", "Severe"}
