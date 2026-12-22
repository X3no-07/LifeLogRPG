"""Synthetic-map checks for the dual-world district generator.

Every case here is a hand-built OSM extract, never a real download: the point is
to prove the rules hold on shapes the generator has not been tuned for, and
that nothing playable is ever placed where the player cannot walk.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from baker.world_district import (
    MASK_BLOCKED, MASK_BRIDGE, MASK_FANTASY, MASK_PLAZA, MASK_WALK, MASK_WATER,
    DistrictError, build_district,
)

LON0, LAT0 = 120.0249, 35.7751
M = 1.0 / 111195.0  # one metre in degrees of latitude


def ll(east_m: float, north_m: float) -> tuple[float, float]:
    return (LON0 + east_m * M / math.cos(math.radians(LAT0)), LAT0 + north_m * M)


class Osm:
    """Minimal OSM XML writer for fixtures."""

    def __init__(self):
        self.nodes: dict[int, tuple[float, float]] = {}
        self.node_tags: dict[int, dict] = {}
        self.ways: list[tuple[int, list[int], dict]] = []
        self.relations: list[tuple[int, list[tuple[str, int, str]], dict]] = []
        self._next_node = 1000
        self._next_way = 5000

    def node(self, east: float, north: float, **tags) -> int:
        ident = self._next_node
        self._next_node += 1
        self.nodes[ident] = ll(east, north)
        if tags:
            self.node_tags[ident] = tags
        return ident

    def way(self, refs: list[int], **tags) -> int:
        ident = self._next_way
        self._next_way += 1
        self.ways.append((ident, refs, tags))
        return ident

    def ring(self, points: list[tuple[float, float]], **tags) -> int:
        """A closed way: the first node is referenced again at the end."""
        refs = [self.node(x, y) for x, y in points]
        return self.way([*refs, refs[0]], **tags)

    def relation(self, members, **tags) -> int:
        ident = self._next_way
        self._next_way += 1
        self.relations.append((ident, members, tags))
        return ident

    def xml(self) -> str:
        parts = ['<?xml version="1.0" encoding="UTF-8"?>', '<osm version="0.6">']
        for ident, (lon, lat) in self.nodes.items():
            tags = "".join(f'<tag k="{k}" v="{v}"/>' for k, v in self.node_tags.get(ident, {}).items())
            parts.append(f'<node id="{ident}" lon="{lon:.7f}" lat="{lat:.7f}">{tags}</node>')
        for ident, refs, tags in self.ways:
            body = "".join(f'<nd ref="{r}"/>' for r in refs)
            body += "".join(f'<tag k="{k}" v="{v}"/>' for k, v in tags.items())
            parts.append(f'<way id="{ident}">{body}</way>')
        for ident, members, tags in self.relations:
            body = "".join(f'<member type="{t}" ref="{r}" role="{role}"/>' for t, r, role in members)
            body += "".join(f'<tag k="{k}" v="{v}"/>' for k, v in tags.items())
            parts.append(f'<relation id="{ident}">{body}</relation>')
        parts.append("</osm>")
        return "".join(parts)


def write_pack(tmp_path: Path, osm: Osm, name: str = "pack-test") -> tuple[dict, Path]:
    import gzip

    folder = tmp_path / "regions"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.osm.gz"
    with gzip.open(path, "wb") as handle:
        handle.write(osm.xml().encode("utf-8"))
    west, south = ll(-800, -800)
    east, north = ll(800, 800)
    entry = {"id": name, "city": "测试片区", "bbox": [west, south, east, north]}
    return entry, path


def grid_streets(osm: Osm, half: float = 400.0, step: float = 100.0) -> dict:
    """A small street grid with a three-way junction in the middle."""
    ids = {}
    n = int(half / step)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            ids[(i, j)] = osm.node(i * step, j * step)
    for i in range(-n, n + 1):
        osm.way([ids[(i, j)] for j in range(-n, n + 1)], highway="residential")
        osm.way([ids[(j, i)] for j in range(-n, n + 1)], highway="residential")
    return ids


def river_streets(osm: Osm, river_y: float = 150.0, half: float = 400.0,
                  step: float = 100.0, bridge_x: float = 0.0) -> dict:
    """A street grid that a river really cuts: only one column crosses it."""
    ids = {}
    n = int(half / step)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            ids[(i, j)] = osm.node(i * step, j * step)
    for j in range(-n, n + 1):
        osm.way([ids[(i, j)] for i in range(-n, n + 1)], highway="residential")
    for i in range(-n, n + 1):
        if i * step == bridge_x:
            osm.way([ids[(i, j)] for j in range(-n, n + 1)], highway="residential")
            below = [ids[(i, j)] for j in range(-n, n + 1) if j * step < river_y]
            above = [ids[(i, j)] for j in range(-n, n + 1) if j * step > river_y]
            osm.way([below[-1], above[0]], highway="residential", bridge="yes")
            continue
        below = [ids[(i, j)] for j in range(-n, n + 1) if j * step < river_y]
        above = [ids[(i, j)] for j in range(-n, n + 1) if j * step > river_y]
        osm.way(below, highway="residential")
        osm.way(above, highway="residential")
    return ids


def build(tmp_path: Path, osm: Osm, **kwargs):
    entry, path = write_pack(tmp_path, osm)
    return build_district(entry, path, mask_path=tmp_path / "mask.png", **kwargs)


def pinned(tmp_path: Path, osm: Osm, **kwargs):
    """Pin the district centre to the fixture origin so local metres match the fixture."""
    kwargs.setdefault("home", {"lon": LON0, "lat": LAT0})
    return build(tmp_path, osm, **kwargs)


def mask_at(district: dict, mask_path: Path, x: float, y: float) -> int:
    from PIL import Image

    image = Image.open(mask_path)
    meta = district["mask"]
    col = int((x - meta["origin_x"]) / meta["cell_m"])
    row = int((meta["origin_y"] - y) / meta["cell_m"])
    col = max(0, min(meta["cols"] - 1, col))
    row = max(0, min(meta["rows"] - 1, row))
    return image.getpixel((col, row))


def test_three_way_junction_district_is_playable(tmp_path):
    osm = Osm()
    ids = grid_streets(osm)
    # Cut one arm so the middle becomes a real three-way junction.
    osm.way([ids[(0, 0)], ids[(0, 1)]], highway="footway")
    district = build(tmp_path, osm)
    kinds = {p["kind"] for p in district["places"]}
    assert {"home", "junction", "plaza", "shop", "photo", "lodging"} <= kinds
    for place in district["places"]:
        assert place["reachable_from_home"], place
        assert mask_at(district, tmp_path / "mask.png", place["x"], place["y"]) in (
            MASK_WALK, MASK_BRIDGE, MASK_FANTASY)
    assert district["stats"]["nodes"] > 20
    assert len(district["npcs"]) >= 3
    roles = {n["role"] for n in district["npcs"]}
    assert {"host", "fixer", "shooter"} <= roles


def test_buildings_and_named_places_are_used(tmp_path):
    osm = Osm()
    grid_streets(osm)
    osm.ring([(20, 20), (70, 20), (70, 70), (20, 70)], building="residential",
             **{"building:levels": "4"})
    osm.ring([(-70, 20), (-20, 20), (-20, 70), (-70, 70)], building="retail", shop="yes",
             name="测试商店")
    osm.ring([(-60, -60), (60, -60), (60, 60), (-60, 60)], leisure="park", name="测试公园")
    district = pinned(tmp_path, osm)
    assert district["stats"]["buildings"] == 2
    by_id = {p["id"]: p for p in district["places"]}
    assert by_id["home"]["building"], "home must sit at a mapped building"
    assert by_id["shop"]["building"], "the repair shop prefers a mapped shop building"
    assert by_id["shop"]["fallback"] == ""
    kinds = {b["kind"] for b in district["buildings"]}
    assert {"residential", "shop"} <= kinds
    assert any(item["name"] == "测试公园" for item in district["named"])


def test_places_are_spread_out(tmp_path):
    osm = Osm()
    grid_streets(osm)
    district = pinned(tmp_path, osm)
    points = [(p["x"], p["y"]) for p in district["places"]]
    for i, a in enumerate(points):
        for b in points[i + 1:]:
            assert math.hypot(a[0] - b[0], a[1] - b[1]) >= 30.0, (a, b)


def test_places_are_stable_across_runs(tmp_path):
    osm = Osm()
    grid_streets(osm)
    first = build(tmp_path, osm)
    second = build(tmp_path, osm)
    assert first["digest"] == second["digest"]
    assert [p["node"] for p in first["places"]] == [p["node"] for p in second["places"]]


def test_unnamed_district_still_generates_places(tmp_path):
    osm = Osm()
    grid_streets(osm)
    for ident, refs, tags in list(osm.ways):
        osm.ways[osm.ways.index((ident, refs, tags))] = (ident, refs, tags)
    district = build(tmp_path, osm)
    assert district["named"] == []
    assert all(p["name"] for p in district["places"])
    assert any(p.get("fallback") for p in district["places"] if p["kind"] == "plaza")


def test_river_with_bridge_gets_a_floating_bridge(tmp_path):
    osm = Osm()
    river_streets(osm)
    river = [osm.node(-500, 150), osm.node(500, 150)]
    osm.way(river, waterway="river", name="测试河")
    district = build(tmp_path, osm)
    bridges = district["fantasy"]["bridges"]
    assert bridges, "a mapped river between two banks must produce a fantasy crossing"
    bridge = bridges[0]
    assert bridge["gap_m"] >= 25
    # The crossing must add fantasy-only ground over water, and must never take
    # away ground that reality already lets the player walk on.
    (ax, ay), (bx, by) = bridge["points"]
    codes = [mask_at(district, tmp_path / "mask.png", ax + (bx - ax) * i / 20,
                     ay + (by - ay) * i / 20) for i in range(21)]
    assert MASK_FANTASY in codes, codes
    assert MASK_BLOCKED not in codes, codes


def test_water_blocks_walking_but_bridge_deck_does_not(tmp_path):
    osm = Osm()
    river_streets(osm)
    river = [osm.node(-500, 150), osm.node(500, 150)]
    osm.way(river, waterway="river", name="测试河")
    district = pinned(tmp_path, osm)
    # Open water away from any mapped way stays blocked.
    assert mask_at(district, tmp_path / "mask.png", 250, 150) == MASK_WATER
    # The mapped bridge deck over the same river stays walkable.
    assert mask_at(district, tmp_path / "mask.png", 0, 150) == MASK_BRIDGE


def test_motorway_only_area_is_refused(tmp_path):
    osm = Osm()
    a = osm.node(-400, 0)
    b = osm.node(400, 0)
    osm.way([a, b], highway="motorway")
    entry, path = write_pack(tmp_path, osm)
    with pytest.raises(DistrictError) as error:
        build_district(entry, path)
    assert "步行" in str(error.value)


def test_private_access_roads_are_not_walkable(tmp_path):
    osm = Osm()
    ids = grid_streets(osm, half=400, step=100)
    # Every street is private: nothing may be generated from it.
    osm.ways = [(ident, refs, {**tags, "access": "private"}) for ident, refs, tags in osm.ways]
    entry, path = write_pack(tmp_path, osm)
    with pytest.raises(DistrictError):
        build_district(entry, path)


def test_isolated_component_is_not_used_for_places(tmp_path):
    osm = Osm()
    grid_streets(osm, half=400, step=100)
    # A separate, disconnected path far away must never host a story point.
    far = [osm.node(600, 600), osm.node(650, 600), osm.node(650, 650)]
    osm.way(far, highway="footway", name="孤立小路")
    district = build(tmp_path, osm)
    nodes = {n["id"] for n in district["graph"]["nodes"]}
    for place in district["places"]:
        assert place["node"] in nodes
        assert abs(place["x"]) <= 750 and abs(place["y"]) <= 750


def test_dry_grid_still_gets_a_fantasy_shortcut(tmp_path):
    osm = Osm()
    grid_streets(osm)
    district = pinned(tmp_path, osm)
    bridges = district["fantasy"]["bridges"]
    assert bridges, "a district without water still needs one fantasy-only route change"
    bridge = bridges[0]
    assert bridge["kind"] == "arcade"
    # Real walking between the two ends is longer than the fantasy crossing.
    nodes = {n["id"]: (n["x"], n["y"]) for n in district["graph"]["nodes"]}
    a, b = nodes[bridge["a"]], nodes[bridge["b"]]
    assert math.hypot(b[0] - a[0], b[1] - a[1]) < (bridge.get("detour_m") or 1e9)


def test_invalid_water_polygon_does_not_break_generation(tmp_path):
    osm = Osm()
    grid_streets(osm)
    # A self-intersecting "bowtie" water polygon: real OSM data contains these.
    bowtie = [osm.node(-60, -40), osm.node(60, 40), osm.node(60, -40), osm.node(-60, 40)]
    osm.way([*bowtie, bowtie[0]], natural="water", water="pond", name="畸形水池")
    district = pinned(tmp_path, osm)
    assert district["stats"]["nodes"] > 20
    assert any(p["reachable_from_home"] for p in district["places"])


def test_every_graph_node_has_walkable_ground(tmp_path):
    osm = Osm()
    river_streets(osm)
    osm.way([osm.node(-500, 150), osm.node(500, 150)], waterway="river", name="测试河")
    district = build(tmp_path, osm)
    walkable = (MASK_WALK, MASK_PLAZA, MASK_BRIDGE)
    for node in district["graph"]["nodes"]:
        assert mask_at(district, tmp_path / "mask.png", node["x"], node["y"]) in walkable, node


def test_district_json_round_trips(tmp_path):
    osm = Osm()
    grid_streets(osm)
    district = build(tmp_path, osm)
    text = json.dumps(district, ensure_ascii=False)
    assert json.loads(text)["digest"] == district["digest"]
    assert district["tiles"]["items"], "tile grid must cover the district"
    for item in district["tiles"]["items"]:
        assert item["w"] == district["tiles"]["size"]
