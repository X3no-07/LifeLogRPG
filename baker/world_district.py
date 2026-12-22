"""Turn one downloaded map pack into a playable dual-world district.

The district is the only thing the exploration game needs from the map: a
walkable graph with stable OSM identities, building and water footprints,
named places, a walkability raster for both worlds, fantasy-only additions,
NPC cast, and the render tile grid. Nothing here invents real-world facts:
shops and people are generated, and every generated role says so.
"""
from __future__ import annotations

import gzip
import hashlib
import math
import random
import xml.etree.ElementTree as ET
from collections import defaultdict, deque
from pathlib import Path

from PIL import Image, ImageDraw

from .zero_key import DONT, WALKABLE, meters, poi_names

SCHEMA_VERSION = 3
EARTH_RADIUS = 6371008.8  # matches runtime_tinyworlds/upstream/projection.js
TILE_SIZE = 1024
DEFAULT_K = 0.8
CELL_M = 2.0

# Raster codes shared with scripts/world/world_data.gd
MASK_BLOCKED = 0
MASK_WALK = 1
MASK_PLAZA = 2
MASK_BRIDGE = 3
MASK_FANTASY = 4
MASK_WATER = 5

ROAD_WIDTH_M = {
    "motorway": 14.0, "trunk": 14.0, "primary": 17.0, "secondary": 14.0,
    "tertiary": 11.0, "residential": 10.0, "living_street": 9.0,
    "unclassified": 9.0, "service": 5.0, "pedestrian": 7.0,
    "footway": 2.6, "path": 2.6, "cycleway": 2.6, "steps": 2.6,
    "track": 3.5, "bridleway": 2.6,
}

WATER_TAGS = {"water", "river", "canal", "stream", "lake", "pond", "reservoir", "basin", "bay"}
GREEN_TAGS = {"park", "garden", "grass", "forest", "wood", "scrub", "meadow", "grassland",
              "recreation_ground", "pitch", "playground", "cemetery", "village_green"}

SURNAMES = ["阿", "老", "小", "大"]
GIVEN = ["远", "禾", "满", "岚", "舟", "禾", "青", "石", "云", "松", "梅", "川", "宁", "禾"]
NAME_POOL = ["阿远", "阿禾", "小满", "阿岚", "老舟", "小青", "阿石", "云松", "梅川", "阿宁"]


class DistrictError(ValueError):
    """A user-facing reason a district cannot be generated."""


def _tags(element) -> dict:
    return {t.get("k"): t.get("v", "") for t in element.findall("tag")}


def read_pack(map_path: Path) -> ET.Element:
    path = Path(map_path)
    if not path.is_file():
        raise DistrictError("找不到这张地图的本地文件，请重新下载。")
    with gzip.open(path, "rb") as handle:
        raw = handle.read()
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        raise DistrictError("这张地图的本地文件已损坏，请重新下载。") from None


def _local_factory(lon0: float, lat0: float):
    m_per_lon = math.pi / 180 * EARTH_RADIUS * math.cos(math.radians(lat0))
    m_per_lat = math.pi / 180 * EARTH_RADIUS

    def to_local(lon: float, lat: float) -> tuple[float, float]:
        return ((lon - lon0) * m_per_lon, (lat - lat0) * m_per_lat)

    def to_lonlat(x: float, y: float) -> tuple[float, float]:
        return (lon0 + x / m_per_lon, lat0 + y / m_per_lat)

    return to_local, to_lonlat


def _walkable_way(tags: dict) -> bool:
    kind = tags.get("highway")
    if kind not in WALKABLE:
        return False
    if tags.get("foot") in DONT:
        return False
    if tags.get("access") in DONT and tags.get("foot") not in ("yes", "designated", "permissive"):
        return False
    return True


def _polygon_area(points) -> float:
    total = 0.0
    for i in range(len(points)):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % len(points)]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def _component(adjacency: dict, start) -> set:
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for other in adjacency.get(node, ()):
            if other not in seen:
                seen.add(other)
                queue.append(other)
    return seen


def _degree(adjacency: dict, node) -> int:
    return len(adjacency.get(node, ()))


def _shortest(adjacency: dict, lengths: dict, a, b) -> float | None:
    """Dijkstra over a small district graph; returns metres or None."""
    import heapq

    seen = {a: 0.0}
    queue = [(0.0, a)]
    while queue:
        cost, node = heapq.heappop(queue)
        if node == b:
            return cost
        if cost > seen.get(node, math.inf):
            continue
        for other in adjacency.get(node, ()):
            step = lengths[(node, other)]
            total = cost + step
            if total < seen.get(other, math.inf):
                seen[other] = total
                heapq.heappush(queue, (total, other))
    return None


def build_district(entry: dict, map_path: Path, *, seed: int = 20261112,
                   home: dict | None = None, half_m: float = 750.0,
                   k: float = DEFAULT_K, mask_path: Path | None = None) -> dict:
    """Build the district description for one downloaded map pack.

    When `mask_path` is given the walkability raster is written there as PNG.
    """
    root = read_pack(map_path)
    nodes_ll = {int(n.get("id")): (float(n.get("lon")), float(n.get("lat")))
                for n in root.findall("node")}
    ways = {int(w.get("id")): w for w in root.findall("way")}

    # ---- walkable graph with stable OSM identities -------------------------
    adjacency: dict[int, dict[int, tuple[float, int, str, bool]]] = defaultdict(dict)
    blocked_nodes = set()
    for node in root.findall("node"):
        t = _tags(node)
        if t.get("barrier") and (t.get("foot") in DONT or
                                (t.get("access") in DONT and t.get("foot") not in ("yes", "designated", "permissive"))):
            blocked_nodes.add(int(node.get("id")))
    road_ways = []
    for ident, way in ways.items():
        t = _tags(way)
        if not _walkable_way(t):
            continue
        refs = [int(n.get("ref")) for n in way.findall("nd")]
        kind = t.get("highway")
        bridge = t.get("bridge") not in (None, "", "no")
        tunnel = t.get("tunnel") not in (None, "", "no")
        if tunnel:
            continue
        road_ways.append({"id": ident, "kind": kind, "refs": refs, "bridge": bridge,
                          "width": _positive(t.get("width")), "name": t.get("name", "")})
        for a, b in zip(refs, refs[1:]):
            if a == b or a in blocked_nodes or b in blocked_nodes:
                continue
            if a not in nodes_ll or b not in nodes_ll:
                continue
            length = meters(nodes_ll[a], nodes_ll[b])
            if length <= 0:
                continue
            for u, v in ((a, b), (b, a)):
                old = adjacency[u].get(v)
                if not old or length < old[0]:
                    adjacency[u][v] = (length, ident, kind, bridge)
    if not adjacency:
        raise DistrictError("这片区域没有可步行的道路，请换一个中心点或扩大范围。")

    # ---- pick the district centre -----------------------------------------
    centre_id = _pick_centre(adjacency, nodes_ll, home, entry.get("bbox"))
    lon0, lat0 = nodes_ll[centre_id]
    to_local, to_lonlat = _local_factory(lon0, lat0)

    inside = {n: to_local(*nodes_ll[n]) for n in adjacency
              if abs(to_local(*nodes_ll[n])[0]) <= half_m and abs(to_local(*nodes_ll[n])[1]) <= half_m}
    if len(inside) < 8:
        raise DistrictError("这片区域的可步行路网太小，无法生成街区，请换一个中心点。")
    clipped = {n: [o for o in adjacency[n] if o in inside] for n in inside}
    reachable = _component(clipped, centre_id) if centre_id in inside else set()
    if len(reachable) < 8:
        # Fall back to the largest component inside the district square.
        best: set = set()
        remaining = set(inside)
        while remaining:
            start = next(iter(remaining))
            comp = _component(clipped, start)
            if len(comp) > len(best):
                best = comp
            remaining -= comp
        reachable = best
    if len(reachable) < 8:
        raise DistrictError("这片区域没有连成一片的步行路网，请换一个中心点。")
    if centre_id not in reachable:
        centre_id = min(reachable, key=lambda n: math.hypot(*inside[n]))
        lon0, lat0 = nodes_ll[centre_id]
        to_local, to_lonlat = _local_factory(lon0, lat0)
        inside = {n: to_local(*nodes_ll[n]) for n in reachable}

    order = sorted(reachable)
    index = {n: i for i, n in enumerate(order)}
    graph_nodes = [{"id": f"n{n}", "osm": n, "x": round(inside[n][0], 2), "y": round(inside[n][1], 2)}
                   for n in order]
    graph_edges = []
    lengths: dict[tuple[int, int], float] = {}
    for a in order:
        for b, (length, way_id, kind, bridge) in adjacency[a].items():
            if b not in index:
                continue
            lengths[(a, b)] = length
            if a < b:
                graph_edges.append({"a": index[a], "b": index[b], "m": round(length, 2),
                                    "way": f"w{way_id}", "kind": kind, "bridge": bridge})
    local_adj = {n: [o for o in adjacency[n] if o in index] for n in order}

    # ---- footprints --------------------------------------------------------
    buildings, water, green, plazas = [], [], [], []
    for ident, way in ways.items():
        t = _tags(way)
        refs = [int(n.get("ref")) for n in way.findall("nd")]
        pts = [to_local(*nodes_ll[r]) for r in refs if r in nodes_ll]
        if len(pts) < 2:
            continue
        closed = len(refs) >= 4 and refs[0] == refs[-1]
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        if abs(cx) > half_m + 120 or abs(cy) > half_m + 120:
            continue
        if t.get("building") or t.get("building:part"):
            if not closed or len(pts) < 3:
                continue
            category = _building_category(t)
            buildings.append({
                "id": f"b{ident}", "osm": ident,
                "poly": [[round(x, 1), round(y, 1)] for x, y in pts],
                "kind": category, "name": _display_name(t),
                "height_m": _positive(t.get("height")),
                "levels": _positive(t.get("building:levels")),
            })
        elif t.get("natural") == "water" or t.get("waterway") in WATER_TAGS or t.get("landuse") == "reservoir":
            if closed and len(pts) >= 3:
                water.append({"id": f"wa{ident}", "osm": ident,
                              "poly": [[round(x, 1), round(y, 1)] for x, y in pts],
                              "kind": t.get("water") or t.get("waterway") or "water",
                              "name": _display_name(t)})
            else:
                water.append({"id": f"wl{ident}", "osm": ident, "line": True,
                              "poly": [[round(x, 1), round(y, 1)] for x, y in pts],
                              "kind": t.get("waterway") or "water", "name": _display_name(t)})
        elif t.get("leisure") in GREEN_TAGS or t.get("landuse") in GREEN_TAGS or t.get("natural") in ("wood", "scrub", "grassland"):
            if closed and len(pts) >= 3:
                green.append({"id": f"g{ident}", "osm": ident,
                              "poly": [[round(x, 1), round(y, 1)] for x, y in pts],
                              "kind": t.get("leisure") or t.get("landuse") or t.get("natural")})
        elif (t.get("highway") == "pedestrian" and closed) or t.get("place") == "square":
            if len(pts) >= 3:
                plazas.append({"id": f"p{ident}", "osm": ident,
                               "poly": [[round(x, 1), round(y, 1)] for x, y in pts],
                               "name": _display_name(t)})
    for relation in root.findall("relation"):
        t = _tags(relation)
        if t.get("type") != "multipolygon" or not (t.get("natural") == "water" or t.get("landuse") == "reservoir"):
            continue
        outer = []
        for member in relation.findall("member"):
            if member.get("type") != "way" or member.get("role") not in ("outer", ""):
                continue
            way = ways.get(int(member.get("ref")))
            if way is None:
                continue
            refs = [int(n.get("ref")) for n in way.findall("nd")]
            pts = [to_local(*nodes_ll[r]) for r in refs if r in nodes_ll]
            if len(pts) >= 3:
                outer.append(pts)
        if outer:
            water.append({"id": f"wr{relation.get('id')}", "osm": int(relation.get("id")),
                          "poly": [[round(x, 1), round(y, 1)] for x, y in max(outer, key=len)],
                          "kind": t.get("water") or "water", "name": _display_name(t)})

    # ---- named places from the same rules the diary matcher uses ----------
    named = []
    for obj in root:
        t = _tags(obj)
        for name, score, category in poi_names(t, obj.tag):
            if obj.tag == "node":
                ident = int(obj.get("id"))
                if ident not in nodes_ll:
                    continue
                point = to_local(*nodes_ll[ident])
            elif obj.tag == "way":
                ident = int(obj.get("id"))
                way = ways.get(ident)
                if way is None:
                    continue
                refs = [int(n.get("ref")) for n in way.findall("nd")]
                pts = [to_local(*nodes_ll[r]) for r in refs if r in nodes_ll]
                if not pts:
                    continue
                point = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
            else:
                continue
            if abs(point[0]) > half_m or abs(point[1]) > half_m:
                continue
            named.append({"name": name, "category": category, "score": score,
                          "osm": f"{obj.tag[0]}{ident}", "x": round(point[0], 1), "y": round(point[1], 1)})

    # ---- places -----------------------------------------------------------
    rng = random.Random(seed)
    places = _pick_places(order, inside, local_adj, lengths, buildings, plazas, water,
                          named, half_m, rng)

    # ---- fantasy layer ----------------------------------------------------
    water_geom = _water_geometry(water)
    fantasy = _fantasy_layer(places, order, inside, local_adj, lengths, buildings, water,
                             named, half_m, rng, water_geom)

    # ---- cast -------------------------------------------------------------
    npcs = _cast(places, rng)

    # ---- walkability raster ----------------------------------------------
    mask, image = _raster(order, inside, local_adj, adjacency, ways, nodes_ll, to_local,
                          buildings, water, plazas, places, fantasy, half_m, water_geom)
    if mask_path is not None:
        mask_path = Path(mask_path)
        mask_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = mask_path.with_name(mask_path.name + ".tmp")
        image.save(temporary, format="PNG")
        temporary.replace(mask_path)

    district = {
        "version": SCHEMA_VERSION,
        "pack_id": entry.get("id", ""),
        "area": entry.get("city", ""),
        "seed": seed,
        "origin": {"lon": round(lon0, 7), "lat": round(lat0, 7)},
        "geo": {"lon0": round(lon0, 7), "lat0": round(lat0, 7), "betaDeg": 0.0,
                "k": k, "kz": round(k * math.sqrt(1.5), 6)},
        "bounds": entry.get("bbox", []),
        "district": {"half_m": half_m, "cell_m": CELL_M},
        "graph": {"nodes": graph_nodes, "edges": graph_edges},
        "buildings": buildings,
        "water": water,
        "green": green,
        "plazas": plazas,
        "named": named,
        "places": places,
        "fantasy": fantasy,
        "npcs": npcs,
        "mask": mask,
        "tiles": _tiles(half_m, k),
        "stats": {"nodes": len(graph_nodes), "edges": len(graph_edges),
                  "buildings": len(buildings), "water": len(water),
                  "named": len(named), "reachable": len(reachable)},
    }
    district["digest"] = hashlib.sha256(
        repr((district["version"], district["pack_id"], district["origin"],
              district["geo"], len(graph_nodes), len(buildings), seed)).encode()
    ).hexdigest()[:16]
    return district


def _positive(value, maximum=400.0):
    try:
        parsed = float(str(value).strip().removesuffix("m"))
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) and 0 < parsed <= maximum else None


def _display_name(tags: dict) -> str:
    for key in ("name", "name:zh", "name:zh-Hans", "official_name"):
        value = tags.get(key, "").strip()
        if value:
            return value[:60]
    return ""


def _building_category(tags: dict) -> str:
    building = tags.get("building", "")
    if tags.get("shop") or building in ("retail", "supermarket", "shop"):
        return "shop"
    if tags.get("amenity") in ("restaurant", "cafe", "fast_food", "marketplace"):
        return "food"
    if building in ("residential", "apartments", "dormitory", "house", "detached"):
        return "residential"
    if building in ("commercial", "office") or tags.get("office"):
        return "commercial"
    if tags.get("amenity") in ("school", "college", "university", "hospital", "library"):
        return "public"
    return building or "yes"


def _pick_centre(adjacency: dict, nodes_ll: dict, home: dict | None, bounds=None):
    if home and "lon" in home and "lat" in home:
        target = (float(home["lon"]), float(home["lat"]))
        best = min(adjacency, key=lambda n: meters(nodes_ll[n], target))
        if meters(nodes_ll[best], target) > 400:
            raise DistrictError("所选家的位置离可步行路网太远，请换一个位置。")
        return best
    # Prefer a real junction of the largest walkable component, as close to the
    # downloaded pack's centre as possible so the district stays inside it.
    best_component: set = set()
    remaining = set(adjacency)
    while remaining:
        start = next(iter(remaining))
        comp = _component(adjacency, start)
        if len(comp) > len(best_component):
            best_component = comp
        remaining -= comp
    candidates = [n for n in best_component if _degree(adjacency, n) >= 3]
    if not candidates:
        candidates = list(best_component)
    if bounds and len(bounds) == 4:
        west, south, east, north = bounds
        middle = ((west + east) / 2.0, (south + north) / 2.0)
        return min(candidates, key=lambda n: (round(meters(nodes_ll[n], middle), -1), -_degree(adjacency, n), n))
    return max(candidates, key=lambda n: (_degree(adjacency, n), n))


def _nearest_node(order, inside, point, allowed=None):
    pool = [n for n in order if allowed is None or n in allowed]
    if not pool:
        return None
    return min(pool, key=lambda n: math.hypot(inside[n][0] - point[0], inside[n][1] - point[1]))


def _pick_places(order, inside, local_adj, lengths, buildings, plazas, water, named,
                 half_m, rng) -> list:
    """Choose the fixed points the first story needs, always reachable and returnable."""
    places: list[dict] = []
    claimed: list[tuple[float, float]] = []
    MIN_GAP = 45.0

    def node_xy(node):
        return round(inside[node][0], 2), round(inside[node][1], 2)

    def free(node) -> bool:
        x, y = inside[node]
        return all(math.hypot(x - cx, y - cy) >= MIN_GAP for cx, cy in claimed)

    def claim(node):
        claimed.append(inside[node])
        return node

    def nearest_free(point):
        pool = [n for n in order if free(n)]
        if not pool:
            pool = list(order)
        return min(pool, key=lambda n: (math.hypot(inside[n][0] - point[0],
                                                  inside[n][1] - point[1]), n))

    def far_free(origin, minimum_m):
        ox, oy = inside[origin]
        pool = [n for n in order if free(n)
                and math.hypot(inside[n][0] - ox, inside[n][1] - oy) >= minimum_m]
        if not pool:
            pool = [n for n in order if free(n)] or list(order)
        pool.sort(key=lambda n: (math.hypot(inside[n][0] - ox, inside[n][1] - oy), n))
        return pool[0]

    def add(kind, node, name, **extra):
        if node is None:
            return None
        x, y = node_xy(node)
        entry = {"id": kind, "kind": kind, "name": name, "node": f"n{node}",
                 "x": x, "y": y, "generated": extra.pop("generated", True)}
        entry.update(extra)
        places.append(entry)
        return entry

    centre = min(order, key=lambda n: math.hypot(*inside[n]))
    junction = max((n for n in order if _degree(local_adj, n) >= 3),
                   key=lambda n: (_degree(local_adj, n), -math.hypot(*inside[n])), default=centre)
    claim(junction)
    add("junction", junction, "路口")

    # Home: a residential building near the junction, else the nearest building.
    home_building = None
    candidates = [b for b in buildings if b["kind"] == "residential"]
    if not candidates:
        candidates = buildings
    if candidates:
        jx, jy = inside[junction]
        home_building = min(candidates, key=lambda b: math.hypot(
            _centroid(b["poly"])[0] - jx, _centroid(b["poly"])[1] - jy))
    home_node = nearest_free(_centroid(home_building["poly"])) if home_building else far_free(junction, 60.0)
    if home_node is None:
        home_node = junction
    claim(home_node)
    add("home", home_node, "家", building=home_building["id"] if home_building else "",
        generated=False)

    # Screening spot: a mapped plaza if one is walkable, otherwise a wide road node.
    plaza_node = None
    if plazas:
        plaza_node = nearest_free(_centroid(plazas[0]["poly"]))
    if plaza_node is None:
        plaza_node = nearest_free((inside[junction][0] * 0.4, inside[junction][1] * 0.4))
    claim(plaza_node)
    add("plaza", plaza_node, "放映点", fallback="流动放映摊" if not plazas else "")

    # Repair shop: a mapped shop building near the plaza, otherwise a generated stall.
    shop_building = None
    shops = [b for b in buildings if b["kind"] in ("shop", "commercial", "food")]
    if shops:
        px, py = inside[plaza_node]
        shop_building = min(shops, key=lambda b: math.hypot(_centroid(b["poly"])[0] - px,
                                                            _centroid(b["poly"])[1] - py))
    shop_node = nearest_free(_centroid(shop_building["poly"])) if shop_building else None
    if shop_node is None:
        shop_node = far_free(plaza_node, 120.0)
    claim(shop_node)
    add("shop", shop_node, "修理铺", building=shop_building["id"] if shop_building else "",
        fallback="" if shop_building else "虚构的流动修理摊")

    # Photo corner: a named viewpoint/park if present, else a quiet node.
    photo_node = None
    scenic = [n for n in named if n["category"] in ("viewpoint", "park", "garden", "attraction", "museum")]
    if scenic:
        photo_node = nearest_free((scenic[0]["x"], scenic[0]["y"]))
    if photo_node is None:
        photo_node = far_free(plaza_node, 90.0)
    claim(photo_node)
    add("photo", photo_node, "摄影角", named=scenic[0]["name"] if scenic else "")

    # A second home for the cast, away from the player's home.
    other_node = far_free(home_node, 150.0)
    claim(other_node)
    add("lodging", other_node, "住处")

    for place in places:
        place["reachable_from_home"] = _shortest(local_adj, lengths, home_node,
                                                 int(place["node"][1:])) is not None
    return places


def _centroid(poly):
    return (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))


def _neighbour_far_from(order, inside, local_adj, origin, minimum_m, rng):
    """A walkable node at least `minimum_m` away from `origin`, still connected."""
    ox, oy = inside[origin]
    pool = [n for n in order if math.hypot(inside[n][0] - ox, inside[n][1] - oy) >= minimum_m]
    if not pool:
        pool = list(order)
    pool.sort(key=lambda n: (math.hypot(inside[n][0] - ox, inside[n][1] - oy), n))
    return pool[0]


def _water_geometry(water):
    """One valid shapely geometry for every mapped water area and channel."""
    from shapely import make_valid
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union

    shapes = []
    for item in water:
        points = item["poly"]
        try:
            if item.get("line"):
                if len(points) >= 2:
                    shape = LineString(points).buffer(4.0)
                else:
                    continue
            elif len(points) >= 3:
                shape = Polygon(points)
            else:
                continue
            if not shape.is_valid:
                shape = make_valid(shape)
            if not shape.is_empty:
                shapes.append(shape)
        except Exception:
            continue
    if not shapes:
        return None
    try:
        merged = unary_union(shapes)
        if not merged.is_valid:
            merged = make_valid(merged)
    except Exception:
        merged = unary_union([make_valid(s) for s in shapes])
    return None if merged.is_empty else merged


def _fantasy_layer(places, order, inside, local_adj, lengths, buildings, water, named,
                   half_m, rng, water_geom) -> dict:
    """Fantasy-only geometry: a floating bridge over water, lamps, signs, a den."""
    by_id = {p["id"]: p for p in places}
    home_node = int(by_id["home"]["node"][1:])

    # Floating bridge: from a node next to water to the closest node across it;
    # without water, a fantasy-only elevated walk across a block.
    bridge = _floating_bridge(order, inside, local_adj, lengths, water_geom, home_node)
    if bridge is None:
        bridge = _dry_shortcut_bridge(order, inside, local_adj, lengths, home_node, half_m)

    lamps = []
    lamp_nodes = _lamp_nodes(order, inside, local_adj)
    for i, node in enumerate(lamp_nodes):
        lamps.append({"id": f"lamp{i}", "node": f"n{node}",
                      "x": round(inside[node][0], 2), "y": round(inside[node][1], 2)})

    signs = []
    for item in named[:24]:
        signs.append({"id": f"sign{len(signs)}", "name": item["name"], "x": item["x"], "y": item["y"],
                      "category": item["category"]})

    den_node = _den_node(order, inside, local_adj, home_node, by_id, half_m)
    den = {"id": "den", "node": f"n{den_node}", "x": round(inside[den_node][0], 2),
           "y": round(inside[den_node][1], 2), "name": "灯兽的街角"}

    return {"bridges": [bridge] if bridge else [], "lamps": lamps, "signs": signs, "dens": [den]}


def _floating_bridge(order, inside, local_adj, lengths, water_geom, home_node):
    """Find a real water gap and a pair of walkable banks close enough to bridge."""
    if water_geom is None:
        return None
    from shapely.geometry import LineString, Point

    banks = [n for n in order
             if not water_geom.contains(Point(inside[n]))
             and water_geom.distance(Point(inside[n])) <= 60.0]
    if len(banks) < 2:
        return None
    best = None
    for a in banks:
        for b in banks:
            if a >= b:
                continue
            ax, ay = inside[a]
            bx, by = inside[b]
            gap = math.hypot(bx - ax, by - ay)
            if gap < 25.0 or gap > 220.0:
                continue
            crossing = LineString([(ax, ay), (bx, by)])
            # The straight line must actually travel over water, not graze it.
            try:
                if water_geom.intersection(crossing).length < 5.0:
                    continue
            except Exception:
                continue
            # Only a crossing that changes the route is worth building: skip
            # pairs reality already joins with a comparable walk.
            walked = _shortest(local_adj, lengths, a, b)
            if walked is not None and walked <= gap * 2.5 + 60.0:
                continue
            cost = gap + 0.15 * math.hypot(ax - inside[home_node][0], ay - inside[home_node][1])
            if walked is None:
                cost -= 120.0
            if best is None or cost < best[0]:
                best = (cost, a, b, gap)
    if best is None:
        return None
    _, a, b, gap = best
    return {"id": "float1", "kind": "floating", "a": f"n{a}", "b": f"n{b}",
            "points": [[round(inside[a][0], 2), round(inside[a][1], 2)],
                       [round(inside[b][0], 2), round(inside[b][1], 2)]],
            "gap_m": round(gap, 1)}


def _dry_shortcut_bridge(order, inside, local_adj, lengths, home_node, half_m):
    """A fantasy-only elevated walk between two streets that reality makes you detour around."""
    hx, hy = inside[home_node]
    inner = [n for n in order if math.hypot(*inside[n]) <= half_m * 0.85]
    if len(inner) < 2:
        return None
    best = None
    for i, a in enumerate(inner):
        ax, ay = inside[a]
        if abs(ax - hx) > 420 or abs(ay - hy) > 420:
            continue
        for b in inner[i + 1:]:
            bx, by = inside[b]
            gap = math.hypot(bx - ax, by - ay)
            if gap < 30.0 or gap > 180.0:
                continue
            walked = _shortest(local_adj, lengths, a, b)
            if walked is not None and walked < max(70.0, gap * 1.2 + 20.0):
                continue
            cost = gap + 0.25 * math.hypot((ax + bx) / 2 - hx, (ay + by) / 2 - hy)
            if best is None or cost < best[0]:
                best = (cost, a, b, gap, walked)
    if best is None:
        return None
    _, a, b, gap, walked = best
    return {"id": "float1", "kind": "arcade", "a": f"n{a}", "b": f"n{b}",
            "points": [[round(inside[a][0], 2), round(inside[a][1], 2)],
                       [round(inside[b][0], 2), round(inside[b][1], 2)]],
            "gap_m": round(gap, 1), "detour_m": round(walked, 1) if walked is not None else None}


def _lamp_nodes(order, inside, local_adj):
    """Evenly spread lamp posts on walkable nodes, so afterglow is collectable."""
    chosen: list[int] = []
    for node in order:
        x, y = inside[node]
        if all(math.hypot(x - inside[other][0], y - inside[other][1]) >= 85.0 for other in chosen):
            chosen.append(node)
        if len(chosen) >= 12:
            break
    return chosen


def _den_node(order, inside, local_adj, home_node, by_id, half_m):
    """A corner of the district: a low-degree node far from home but inside the tiles."""
    hx, hy = inside[home_node]
    inner = [n for n in order if math.hypot(*inside[n]) <= half_m * 0.82]
    pool = [n for n in inner if _degree(local_adj, n) <= 2]
    if not pool:
        pool = inner or list(order)
    pool.sort(key=lambda n: (-math.hypot(inside[n][0] - hx, inside[n][1] - hy), n))
    return pool[0]


def _cast(places, rng) -> list:
    """Three fixed-identity residents plus a bystander, all generated characters."""
    by_id = {p["id"]: p for p in places}
    names = [n for n in NAME_POOL if n not in ("阿远", "阿禾", "小满")]
    rng.shuffle(names)
    cast = [
        {"id": "host", "role": "host", "name": "阿禾", "title": "店主",
         "home": by_id["lodging"]["node"], "work": by_id["plaza"]["node"],
         "personality": {"keep_promises": 0.8, "warmth": 0.7, "patience": 0.55, "ambition": 0.5}},
        {"id": "fixer", "role": "fixer", "name": "阿远", "title": "修理师",
         "home": by_id["shop"]["node"], "work": by_id["shop"]["node"],
         "personality": {"keep_promises": 0.75, "warmth": 0.65, "patience": 0.6, "ambition": 0.4}},
        {"id": "shooter", "role": "shooter", "name": "小满", "title": "摄影爱好者",
         "home": by_id["photo"]["node"], "work": by_id["photo"]["node"],
         "personality": {"keep_promises": 0.6, "warmth": 0.8, "patience": 0.75, "ambition": 0.7}},
        {"id": "bystander", "role": "bystander", "name": names[0], "title": "路人",
         "home": by_id["lodging"]["node"], "work": by_id["junction"]["node"],
         "personality": {"keep_promises": 0.5, "warmth": 0.4, "patience": 0.5, "ambition": 0.3}},
    ]
    return cast


def _raster(order, inside, local_adj, adjacency, ways, nodes_ll, to_local,
            buildings, water, plazas, places, fantasy, half_m, water_geom):
    """Walkability for both worlds, one byte per cell."""
    from shapely.geometry import LineString

    cols = rows = int(round(half_m * 2 / CELL_M))
    image = Image.new("L", (cols, rows), MASK_BLOCKED)
    draw = ImageDraw.Draw(image)

    def cell(x, y):
        return ((x + half_m) / CELL_M, (half_m - y) / CELL_M)

    for item in buildings:
        pts = [cell(x, y) for x, y in item["poly"]]
        if len(pts) >= 3:
            draw.polygon(pts, fill=MASK_BLOCKED)
    for item in plazas:
        pts = [cell(x, y) for x, y in item["poly"]]
        if len(pts) >= 3:
            draw.polygon(pts, fill=MASK_PLAZA)

    edges = []
    for a in order:
        for b, (length, way_id, kind, bridge) in adjacency[a].items():
            if b not in local_adj or a >= b:
                continue
            width = ROAD_WIDTH_M.get(kind, 6.0)
            way = ways.get(way_id)
            if way is not None:
                explicit = _positive(_tags(way).get("width"), 60)
                if explicit and 2 <= explicit <= 60:
                    width = explicit
            edges.append((a, b, width, bridge))

    def paint(edge, code):
        a, b, width, _ = edge
        ax, ay = cell(*inside[a])
        bx, by = cell(*inside[b])
        draw.line([(ax, ay), (bx, by)], fill=code, width=max(1, int(round(width / CELL_M))))

    for edge in edges:
        paint(edge, MASK_WALK)
    for item in water:
        pts = [cell(x, y) for x, y in item["poly"]]
        if len(pts) >= 3 and not item.get("line"):
            draw.polygon(pts, fill=MASK_WATER)
        elif len(pts) >= 2:
            draw.line(pts, fill=MASK_WATER, width=max(1, int(8 / CELL_M)))
    # A mapped way that crosses water keeps its deck walkable in both worlds,
    # so the raster never disagrees with the walk graph.
    if water_geom is not None:
        for edge in edges:
            a, b, _, bridge = edge
            segment = LineString([inside[a], inside[b]])
            if bridge or (water_geom.intersects(segment)
                          and water_geom.intersection(segment).length > 0.5):
                paint(edge, MASK_BRIDGE)
    for bridge in fantasy.get("bridges", []):
        # Fantasy-only decking never removes a way that is already walkable in
        # reality: it is painted only where the player currently cannot stand.
        overlay = Image.new("L", (cols, rows), MASK_BLOCKED)
        ImageDraw.Draw(overlay).line([cell(x, y) for x, y in bridge["points"]],
                                     fill=MASK_FANTASY, width=max(2, int(round(5.0 / CELL_M))))
        box = overlay.getbbox()
        if box:
            pixels = image.load()
            over = overlay.load()
            for row in range(box[1], box[3]):
                for col in range(box[0], box[2]):
                    if over[(col, row)] == MASK_FANTASY and pixels[(col, row)] in (
                            MASK_BLOCKED, MASK_WATER):
                        pixels[(col, row)] = MASK_FANTASY
    # Every walk-graph node must have standable ground on the raster too,
    # otherwise a thin footway or a bank cell could block the player where the
    # graph (and therefore every NPC) can walk.
    pixels = image.load()
    for node in order:
        cx, cy = cell(*inside[node])
        col, row = int(cx), int(cy)
        if 0 <= col < cols and 0 <= row < rows:
            if pixels[col, row] in (MASK_BLOCKED, MASK_WATER):
                for drow in range(-1, 2):
                    for dcol in range(-1, 2):
                        c2, r2 = col + dcol, row + drow
                        if 0 <= c2 < cols and 0 <= r2 < rows and pixels[c2, r2] in (MASK_BLOCKED, MASK_WATER):
                            pixels[c2, r2] = MASK_WALK
    # Story points and doors always get a small walkable pad so nothing is
    # ever placed where the player cannot stand.
    for place in places:
        cx, cy = cell(place["x"], place["y"])
        draw.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=MASK_WALK)

    meta = {"file": "mask.png", "cell_m": CELL_M, "cols": cols, "rows": rows,
            "origin_x": -half_m, "origin_y": half_m, "codes": {
                "blocked": MASK_BLOCKED, "walk": MASK_WALK, "plaza": MASK_PLAZA,
                "bridge": MASK_BRIDGE, "fantasy": MASK_FANTASY, "water": MASK_WATER}}
    return meta, image


def _tiles(half_m: float, k: float) -> dict:
    """Projected tile grid covering the district square."""
    width = int(math.ceil(2 * half_m * k / TILE_SIZE))
    height = int(math.ceil(half_m * k / TILE_SIZE))
    x0 = -int(math.ceil(half_m * k))
    y0 = -int(math.ceil(half_m * k / 2))
    items = []
    for cy in range(height):
        for cx in range(width):
            items.append({"id": f"t{cx}_{cy}", "cx": cx, "cy": cy,
                          "x0": x0 + cx * TILE_SIZE, "y0": y0 + cy * TILE_SIZE,
                          "w": TILE_SIZE, "h": TILE_SIZE,
                          "ground": f"tiles/{cx}_{cy}_ground.png",
                          "front": f"tiles/{cx}_{cy}_front.png"})
    return {"size": TILE_SIZE, "cols": width, "rows": height, "x0": x0, "y0": y0, "items": items}


def write_district(district: dict, folder: Path) -> Path:
    """Write district.json atomically; the folder is a world resource directory."""
    import json

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "district.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(district, ensure_ascii=False, separators=(",", ":")),
                         encoding="utf-8")
    temporary.replace(target)
    return target


def write_mask(district: dict, folder: Path, image: Image.Image) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / district["mask"]["file"]
    temporary = target.with_name(target.name + ".tmp")
    image.save(temporary, format="PNG")
    temporary.replace(target)
    return target
