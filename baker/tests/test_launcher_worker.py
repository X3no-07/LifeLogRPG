import json
from pathlib import Path
from unittest.mock import patch
import pytest
from baker.launcher_worker import main, LauncherError, _bake


def test_worker_validates_city_and_does_not_ask_for_keys(tmp_path):
    request=tmp_path/"request.json"
    request.write_text(json.dumps(dict(input="去这里", city="北京", duration=30,output_dir=str(tmp_path))))
    assert main([str(request)])==1
    assert not request.exists()
    data=json.loads((tmp_path/"result.json").read_text())
    assert data=={"ok":False,"message":"请选择已有离线地图的城市。","log_path":""}


@pytest.mark.parametrize("city", ["上海", "杭州"])
@pytest.mark.parametrize("duration", [0, 121, -1, None])
def test_worker_rejects_unreasonable_duration(tmp_path,city,duration):
    with pytest.raises(LauncherError,match="回放时长"):
        _bake(dict(input="先去豫园，再去外滩",city=city,duration=duration,output_dir=str(tmp_path)),lambda s:None)


def test_missing_map_never_falls_back_to_network(tmp_path):
    worker_file=tmp_path/"runtime"/"baker"/"launcher_worker.py"
    with patch("baker.launcher_worker.__file__",str(worker_file)), patch("urllib.request.urlopen",side_effect=AssertionError("unexpected network")):
        with pytest.raises(LauncherError,match="找不到上海离线地图"):
            _bake(dict(input="先去豫园，再去外滩",city="上海",duration=30,output_dir=str(tmp_path)),lambda s:None)


def test_unexpected_internal_errors_are_safe(tmp_path):
    request=tmp_path/"request.json"
    request.write_text("{}")
    with patch("baker.launcher_worker._bake",side_effect=RuntimeError("PRIVATE DIARY")):
        assert main([str(request)])==1
    data=json.loads((tmp_path/"result.json").read_text())
    assert not data["ok"] and "PRIVATE DIARY" not in data["message"]


def test_bundled_school_alias_uses_only_the_registered_road_pins(tmp_path):
    import json
    from baker.launcher_worker import _bundled_place_aliases
    from baker.diary_events import mask_quotes
    regions = tmp_path / "regions"
    regions.mkdir()
    source = regions / "jining-schools.osm.gz"
    source.touch()
    title = "济宁两校区"
    school = "济宁学院附属中学总校（太白路）"
    road = "总校附近太白路"
    pin = {"name": road, "osm": "30120261203001", "kind": "pin"}
    (tmp_path/"regions.json").write_text(json.dumps({"regions": [{
        "city": title, "id": "jining-schools", "renderer": "tinyworlds",
        "example_pins": [pin], "example_aliases": {school: road},
    }]}),encoding="utf-8")
    masked = mask_quotes(f'从{school}出发，我说：“{school}。”')
    cooked, aliases = _bundled_place_aliases(masked, source, title, [pin])
    assert aliases == [road] and cooked.startswith(f"从{road}出发")
    assert cooked.count(road) == 1
    for chosen in ([], [{**pin,"osm":"1"}]):
        assert _bundled_place_aliases(masked, source, title, chosen) == (masked, [])
    assert _bundled_place_aliases(masked, source, "济宁", [pin]) == (masked, [])


def test_desktop_tinyworlds_requirement_never_silently_falls_back(tmp_path, monkeypatch):
    import pytest
    from baker import iso_art, westlake_art

    monkeypatch.setattr(westlake_art, "open_region_frame", lambda _: None)
    plan = {"waypoints": [{"lon": 114.1, "lat": 30.5}, {"lon": 114.11, "lat": 30.5}]}
    path = tmp_path / "iso.json"
    with pytest.raises(ValueError, match="Tinyworlds"):
        iso_art.render(plan, {}, 30, "新地区", path, require_tinyworlds=True)
    assert not path.exists()
