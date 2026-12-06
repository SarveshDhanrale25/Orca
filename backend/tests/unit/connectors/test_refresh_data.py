import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts"))
import refresh_data as rd       # noqa: E402


def test_waves_command_matches_the_verified_manual_command():
    cmd = rd.cmems_command("waves", "2026-12-06T00:00:00", "2026-12-09T00:00:00", Path("out"), "w.nc")
    assert cmd[:4] == ["copernicusmarine", "subset", "--dataset-id", "cmems_mod_glo_wav_anfc_0.083deg_PT3H-i"]
    assert cmd.count("-v") == 4 and "VMDR" in cmd and "--minimum-depth" not in cmd
    i = cmd.index("--minimum-longitude")
    assert cmd[i:i + 8] == ["--minimum-longitude", "70.5", "--maximum-longitude", "74.5",
                            "--minimum-latitude", "14.5", "--maximum-latitude", "19.5"]


def test_physics_uses_surface_depth_and_chlorophyll_uses_0_to_1():
    p = rd.cmems_command("physics", "a", "b", Path("o"), "p.nc")
    assert p[p.index("--minimum-depth") + 1] == "0.49402499198913574"
    c = rd.cmems_command("chlorophyll", "a", "b", Path("o"), "c.nc")
    assert c[c.index("--minimum-depth") + 1] == "0" and c[c.index("--maximum-depth") + 1] == "1"


def test_open_meteo_grid_and_urls():
    pts = rd.open_meteo_grid()
    assert len(pts) == 21 * 17 and pts[0] == (14.5, 70.5) and pts[-1] == (19.5, 74.5)
    urls = rd.open_meteo_urls(pts, 5)
    assert len(urls) == 8 and all("wind_speed_unit=ms" in u and "forecast_days=5" in u for u in urls)
    assert max(len(u) for u in urls) < 4000


def test_merge_accepts_list_and_single_object():
    one = {"latitude": 1.0, "longitude": 2.0, "hourly": {"time": []}, "extra": 1}
    merged = rd.merge_open_meteo([[one, one], one])
    assert len(merged["points"]) == 3 and set(merged["points"][0]) == {"latitude", "longitude", "hourly"}
