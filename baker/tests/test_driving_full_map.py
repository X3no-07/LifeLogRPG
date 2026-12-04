"""Long driving legs use the same unmasked, cached region renderer as other map legs."""
import json
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest
from PIL import Image

from baker.multimodal import bake


@pytest.fixture
def driving_map(tmp_path, monkeypatch):
    root = ET.fromstring("""<osm>
<node id="1" lon="116.600" lat="35.400"/>
<node id="2" lon="116.620" lat="35.402"/>
<node id="3" lon="116.652" lat="35.399"/>
<way id="10"><nd ref="1"/><nd ref="2"/><nd ref="3"/><tag k="highway" v="primary"/></way>
</osm>""")
    monkeypatch.setattr("baker.multimodal.load_network", lambda *_: (root, []))
    monkeypatch.setattr("baker.buildings_overlay.augment", lambda osm, *_, **__: (osm, ""))
    hits = [("起点", (1, "node", 1, (116.600, 35.400), "user_pin")),
            ("终点", (1, "node", 3, (116.652, 35.399), "user_pin"))]

    def do_bake(**kwargs):
        log_path = bake("开车", hits, ["driving"], "济宁", tmp_path / "base.osm.gz",
                        tmp_path / "replay", 30, lambda _: None, **kwargs)
        log = json.loads(log_path.read_text())
        leg, = log["legs"]
        assert leg["mode"] == "driving" and leg["meters"] > 4500
        assert "buffer" not in leg
        return log_path.parent / leg["scene"]
    return do_bake


def test_long_driving_uses_the_original_full_map_not_old_prepared_art(driving_map, monkeypatch):
    ground = Image.new("RGBA", (800, 489), "#9caa7b")
    front = Image.new("RGBA", ground.size)
    projection = SimpleNamespace(ground=ground, foreground=front,
        project=lambda p: (round((p[0] - 116.6) * 9000 + 100), round((p[1] - 35.4) * 6000 + 220)),
        vertical_pixels_per_metre=.8)
    monkeypatch.setattr("baker.regional_showcase.prepared_frame", lambda *_: pytest.fail("old prepared art bypassed the full original renderer"))
    monkeypatch.setattr("baker.regional_showcase.has_satellite_layer", lambda *_: False)
    def original(route, _osm, _entry, *, use_prepared, return_meta):
        assert not use_prepared and return_meta and len(route)>1
        return projection, {"pipeline":"Original Tinyworlds"}
    monkeypatch.setattr("baker.desktop_tinyworlds.make_frame", original)
    scene = driving_map(downloaded_region={"id": "test", "bbox": [116.59, 35.39, 116.66, 35.41]},
                        require_tinyworlds=True)
    assert Image.open(scene.with_name("iso-ground.png")).getpixel((0, 0)) == (156, 170, 123, 255)


def test_long_driving_keeps_full_fallback_map(driving_map, monkeypatch):
    monkeypatch.setattr("baker.westlake_art.open_region_frame", lambda *_: None)
    scene = driving_map()
    with Image.open(scene.with_name("iso-ground.png")) as ground:
        assert (36, 55, 58) not in [rgb for _, rgb in ground.convert("RGB").getcolors(ground.width * ground.height)]
        assert ground.getpixel((799, 488)) == (169, 173, 132)
