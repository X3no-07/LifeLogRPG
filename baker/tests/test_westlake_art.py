import json
import pytest
from PIL import Image

from baker.westlake_art import HEIGHT, WIDTH, _map_point, open_frame

GEO = {"lon0": 120.151, "lat0": 30.241, "betaDeg": 0, "k": .5}


def test_original_projection_and_crop(tmp_path):
    rect = dict(x0=-800, y0=-520, w=1600, h=1040)
    meta = dict(geo=GEO, rect=rect)
    (tmp_path / "atlas.json").write_text(json.dumps(meta))
    for name in ("ground", "front"):
        Image.new("RGBA", (1600, 1040), "#45a9ca").save(tmp_path / f"{name}.png")
    route = [(120.151, 30.241), (120.152, 30.242)]
    assert _map_point(*route[0], GEO) == (0, 0)
    frame = open_frame(route, tmp_path)
    assert frame.ground.size == frame.foreground.size == (WIDTH, HEIGHT)
    assert frame.ground.getpixel((100, 90)) == (69, 169, 202, 255)
    a, b = frame.project(route[0]), frame.project(route[1])
    assert b[0] > a[0] and b[1] < a[1]
    assert open_frame([route[0], (120.175, 30.241)], tmp_path) is None
    assert open_frame(route, tmp_path / "missing") is None


def test_bad_dimensions_do_not_produce_misaligned_map(tmp_path):
    rect = dict(x0=-800, y0=-520, w=1600, h=1040)
    (tmp_path / "atlas.json").write_text(json.dumps(dict(geo=GEO, rect=rect)))
    for name in ("ground", "front"):
        Image.new("RGB", (128, 64)).save(tmp_path / f"{name}.png")
    with pytest.raises(ValueError, match="美术包"):
        open_frame([(120.151, 30.241), (120.152, 30.242)], tmp_path)
