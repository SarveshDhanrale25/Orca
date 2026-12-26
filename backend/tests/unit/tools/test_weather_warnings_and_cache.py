import json

import app.tools as tools
from app import cache
from app.config import settings
from conftest import ROOT, WHEN, alert, contract_errors, make_warnings

WN = "2026-12-06T11:30:00+05:30"


def test_weather_ok_when_forecast_and_warnings_are_both_checked(data_dir):
    make_warnings(data_dir / "fixtures" / "warnings", [], newest="2026-12-06T09:00:00+05:30")
    out = tools.get_weather_hazards(lat=18.5, lon=72.0, time=WHEN)
    assert contract_errors("WeatherHazardsOutput", out) == []
    assert out["status"] == "ok" and out["active_warnings"] == [] and len(out["evidence"]) == 2


def test_active_warning_is_returned_in_the_contract_shape(data_dir):
    make_warnings(data_dir / "fixtures" / "warnings", [alert(effective="2026-12-06T00:00:00+05:30")])
    out = tools.get_weather_hazards(lat=18.5, lon=72.0, time=WHEN)
    assert contract_errors("WeatherHazardsOutput", out) == []
    assert out["active_warnings"][0]["issuer"] == "IMD" and out["active_warnings"][0]["severity"] == "watch"


def test_warnings_are_returned_even_if_weather_values_are_missing(data_dir):
    make_warnings(data_dir / "fixtures" / "warnings", [alert(effective="2026-12-06T00:00:00+05:30")])
    out = tools.get_weather_hazards(lat=10.0, lon=72.0, time=WHEN)          # outside the Open-Meteo grid
    assert contract_errors("WeatherHazardsOutput", out) == []
    assert out["status"] == "partial" and len(out["active_warnings"]) == 1
    assert all(m["value"] is None for m in out["hazards"].values())


def test_unconfirmed_warnings_downgrade_to_partial(data_dir):
    make_warnings(data_dir / "fixtures" / "warnings", [], newest=None)          # dead feed
    out = tools.get_weather_hazards(lat=18.5, lon=72.0, time=WHEN)
    assert out["status"] == "partial" and any("could not be confirmed" in x for x in out["limitations"])


def test_weather_includes_the_curated_imd_bulletin_warning_even_without_a_forecast(data_dir):
    make_warnings(data_dir / "fixtures" / "warnings", [], fetched="2026-12-26T10:00:00+05:30",
                  newest="2026-12-26T09:00:00+05:30")
    curated = (ROOT / "data" / "fixtures" / "warnings" / "curated.json").read_text(encoding="utf-8")
    (data_dir / "fixtures" / "warnings" / "curated.json").write_text(curated, encoding="utf-8")
    out = tools.get_weather_hazards(lat=18.5, lon=72.0, time="2026-12-26T12:00:00+05:30")
    assert contract_errors("WeatherHazardsOutput", out) == []
    assert out["status"] == "partial" and len(out["active_warnings"]) == 1
    assert out["active_warnings"][0]["warning_id"] == "IMD-FISHERMAN-20261225-D2"
    ev = [e for e in out["evidence"] if e["source"]["source_id"] == "imd"]
    assert len(ev) == 1 and ev[0]["is_fixture"] is True and ev[0]["confidence"] == "medium"
    assert out["active_warnings"][0]["evidence_ids"] == [ev[0]["evidence_id"]]


# ---------- Redis cache (tested with a fake client) ----------

class FakeRedis:
    def __init__(self): self.store, self.gets, self.fail = {}, 0, False
    def get(self, k):
        if self.fail: raise ConnectionError("down")
        self.gets += 1; return self.store.get(k)
    def setex(self, k, ttl, v):
        if self.fail: raise ConnectionError("down")
        self.store[k] = v


def _install(monkeypatch, client):
    c = cache.ToolCache(client=client, ttl=60)
    monkeypatch.setattr(cache, "_default", c)
    monkeypatch.setattr(cache, "default_cache", lambda: c)
    return c


def test_second_identical_question_is_served_from_the_cache(data_dir, monkeypatch):
    fake = FakeRedis(); _install(monkeypatch, fake)
    calls = []
    fn = cache.cached_tool("t")(lambda **kw: (calls.append(1), {"status": "ok", "v": 1})[1])
    assert fn(lat=1, lon=2) == fn(lat=1, lon=2) == {"status": "ok", "v": 1} and len(calls) == 1
    fn(lat=1, lon=3)
    assert len(calls) == 2


def test_cache_key_changes_when_data_files_change(data_dir, monkeypatch):
    fake = FakeRedis(); _install(monkeypatch, fake)
    calls = []
    fn = cache.cached_tool("t")(lambda **kw: (calls.append(1), {"status": "ok"})[1])
    fn(a=1)
    f = data_dir / "fixtures" / "open_meteo" / "grid.json"
    f.write_text(f.read_text() + " ")                      # a refresh rewrote the file
    fn(a=1)
    assert len(calls) == 2


def test_errors_are_not_cached_and_redis_failure_never_breaks_a_question(data_dir, monkeypatch):
    fake = FakeRedis(); _install(monkeypatch, fake)
    calls = []
    bad = cache.cached_tool("e")(lambda **kw: (calls.append(1), {"status": "error"})[1])
    bad(a=1); bad(a=1)
    assert len(calls) == 2 and fake.store == {}
    fake.fail = True
    ok = cache.cached_tool("f")(lambda **kw: {"status": "ok", "v": 7})
    assert ok(a=1) == {"status": "ok", "v": 7}             # Redis raised, answer still returned


def test_cache_is_off_without_redis_url(data_dir, monkeypatch):
    monkeypatch.setattr(settings, "redis_url", "")
    monkeypatch.setattr(cache, "_default", cache.ToolCache(url=""))
    out = tools.get_ocean_conditions(lat=18.5, lon=72.0, time=WHEN)
    assert out["status"] == "ok"
