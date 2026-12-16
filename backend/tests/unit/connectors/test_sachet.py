import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.connectors import sachet_connector as sc
from app.processing.normaliser import parse_ist
from conftest import alert, make_warnings

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts"))
import refresh_data as rd       # noqa: E402

REAL = (Path(__file__).resolve().parents[2] / "data" / "sachet_himachal_avalanche.xml").read_text(encoding="utf-8")
WHEN = parse_ist("2026-12-07T06:00:00+05:30")
IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 12, 6, 12, 0, tzinfo=IST)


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
    assert w["valid_from"] == "2026-12-06T08:00:00+05:30" and w["evidence_ids"] == [r.evidence["evidence_id"]]
    assert r.evidence["source"]["source_id"] == "sachet_ndma" and r.evidence["is_fixture"] is True


def test_expired_future_cancelled_and_test_alerts_are_not_shown(data_dir):
    alerts = [alert("IN-1_1", expires="2026-12-07T00:00:00+05:30"),                       # already expired at WHEN
              alert("IN-2_2", effective="2026-12-09T00:00:00+05:30", expires="2026-12-10T00:00:00+05:30"),
              alert("IN-3_3"), alert("IN-4_4", msg_type="Cancel", references=["IN-3_3"]),   # 3 is cancelled by 4
              alert("IN-5_5", status="Exercise")]
    assert _sample(data_dir, alerts).alerts == []


@pytest.mark.parametrize("sev,expected", [("Minor", "advisory"), ("Moderate", "watch"), ("Severe", "warning"), ("Extreme", "severe_warning"), ("Unknown", "advisory")])
def test_severity_mapping(data_dir, sev, expected):
    assert _sample(data_dir, [alert(severity=sev)]).alerts[0]["severity"] == expected


def test_dead_feed_means_absence_is_not_confirmed(data_dir):
    r = _sample(data_dir, [], newest=None)
    assert not r.checked and any("no recent items" in n for n in r.notes) and r.evidence["confidence"] == "low"
    old = _sample(data_dir, [alert(sent="2026-11-20T09:00:00+05:30")], newest="2026-11-20T09:00:00+05:30")
    assert not old.checked


def test_old_download_is_flagged_for_live_cache(data_dir):
    make_warnings(data_dir / "processed" / "warnings", [alert()], fetched="2026-12-05T10:00:00+05:30")   # 26 h old at NOW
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
