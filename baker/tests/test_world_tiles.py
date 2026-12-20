"""Render a synthetic district's tile grid with the real Tinyworlds renderer.

Skipped when the local Node runtime (node_modules / signed spatial extension)
is not installed, because those are release assets, not source files.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PIL import Image

from baker.tests.test_world_district import Osm, river_streets, write_pack, ll
from baker.world_district import build_district, write_district
from baker.world_tiles import _node_executable, render_tiles

REPO = Path(__file__).resolve().parents[2]


def runtime_ready() -> bool:
    if _node_executable(REPO) is None:
        return False
    original = REPO / "runtime_tinyworlds" / "original"
    if not (original / "node_modules").is_dir():
        # The upstream renderer path needs no DuckDB extension; only Node.
        return True
    return True


@pytest.mark.skipif(not runtime_ready(), reason="Node runtime for Tinyworlds is not installed")
def test_synthetic_district_tiles_render(tmp_path):
    osm = Osm()
    river_streets(osm)
    osm.way([osm.node(-500, 150), osm.node(500, 150)], waterway="river", name="测试河")
    for i in range(-2, 3):
        for j in (-2, 2):
            x, y = i * 100 + 20, j * 100 + 20
            ring = [osm.node(x, y), osm.node(x + 50, y), osm.node(x + 50, y + 50),
                    osm.node(x, y + 50)]
            osm.way([*ring, ring[0]], building="residential", **{"building:levels": "3"})
    entry, map_path = write_pack(tmp_path, osm, name="pack-tiles")
    district = build_district(entry, map_path, mask_path=tmp_path / "mask.png",
                              home={"lon": ll(0, 0)[0], "lat": ll(0, 0)[1]})
    summary = render_tiles(district, entry, map_path, tmp_path, prefer_original=False)
    assert summary["tiles"] == len(district["tiles"]["items"])
    size = district["tiles"]["size"]
    for item in district["tiles"]["items"]:
        ground = tmp_path / item["ground"]
        front = tmp_path / item["front"]
        assert ground.is_file() and front.is_file()
        with Image.open(ground) as image:
            assert image.size == (size, size)
            # Everything outside the downloaded pack stays transparent so the
            # player never sees invented scenery.
            assert image.getchannel("A").getextrema()[0] == 0
    district["tiles"]["pipeline"] = summary["pipeline"]
    write_district(district, tmp_path)
    assert "Tinyworlds" in summary["pipeline"]
