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
