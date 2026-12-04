"""Replay an ordered sequence of verified offline checkpoints with map cuts."""
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

from .download_regions import _catalog, cache_path
from .regional_map import downloaded_entry
from .place_search import CATEGORY_LABELS
from .route_review import open_index
from .zero_key import meters, validate_pin_road_distance

VISUAL_MODES = frozenset(("generic", "bus", "subway", "train", "hsr", "airplane"))
CUT_SECONDS = 1.0
MAX_STOPS = 10
MAX_SEARCH_RESULTS = 18


def _area(root, label):
    if not isinstance(label, str) or not 1 <= len(label) <= 24:
        raise ValueError("请先为这个地点选择已下载的地区地图。")
    entry = downloaded_entry(root, label)
    if entry is None:
        raise ValueError(f"「{label}」不是可用的已下载地图，请先下载。")
    b = entry.get("bbox")
    if (not isinstance(b, list) or len(b) != 4
            or not all(type(v) in (int, float) and math.isfinite(v) for v in b)
            or not (-180 <= b[0] < b[2] <= 180 and -90 <= b[1] < b[3] <= 90)):
        raise ValueError(f"「{label}」的地图范围不完整，请重新下载。")
    return entry


def _within(row, entry):
    x, y = row
    w, s, e, n = entry["bbox"]
    return w <= x <= e and s <= y <= n


def search(request):
    root = cache_path(request)
    entry = _area(root, request.get("area"))
    query = request.get("query")
    side = request.get("side")
    if (side not in ("origin", "destination", "checkpoint") or not isinstance(query, str)
            or not 2 <= len(query.strip()) <= 60):
        raise ValueError("请输入要搜索的地点（2–60 个字）。")
    query = query.strip()
    west, south, east, north = entry["bbox"]
    center = ((west + east) / 2, (south + north) / 2)
    nearby = []
    # Only use real installed maps. Nearby maps are visited first; a damaged
    # secondary map shouldn't break search in the selected one.
    for row in _catalog(root):
        area = row.get("city")
        if area == entry["city"]:
            continue
        try:
            other = _area(root, area)
        except ValueError:
            continue
        ow, os, oe, on = other["bbox"]
        nearest = (max(ow, min(oe, center[0])), max(os, min(on, center[1])))
        nearby.append((meters(center, nearest), area, other))
    candidates, seen, other_hits = [], set(), []
    for region in [entry] + [v[2] for v in sorted(nearby,key=lambda v:(v[0],v[1]))]:
        secondary = region["id"] != entry["id"]
        try:
            with open_index(Path(region["map_path"])) as index:
                rows = index.search(query)
        except (OSError, EOFError, ET.ParseError):
            if not secondary:
                raise ValueError("所选离线地图无法读取，请检查地图包。") from None
            continue
        for r in rows:
            key = r["kind"], r["osm"]
            if key in seen or not _within((r["lon"],r["lat"]), region):
                continue
            row = {**r, "area": region["city"], "category_label": CATEGORY_LABELS.get(r["category"],"地点")}
            if secondary:
                other_hits.append((r["name"] != query, row))
            else:
                candidates.append(row)
            seen.add(key)
    # Exact matches in fallback maps outrank substring matches in those maps;
    # the selected map always remains at the top.
    candidates += [r for _,r in sorted(other_hits,key=lambda v:v[0])]
    return {"candidates": candidates[:MAX_SEARCH_RESULTS],
            "side": side, "area": entry["city"], "query": query}


def _endpoint(cache, selected):
    if not isinstance(selected, dict):
        raise ValueError("请为每一站选择一张地图和一个地点。")
    entry = _area(cache, selected.get("area"))
    place = selected.get("place")
    is_pin = isinstance(place, dict) and place.get("kind") == "pin"
    with open_index(Path(entry["map_path"])) as index:
        if is_pin:
            index.add_pins([place])
        name, hit = index.select_one(place)
        if not _within(hit[3], entry):
            raise ValueError(f"「{name}」不在「{entry['city']}」的地图范围内，请重新下载或重选。")
        if is_pin:
            # Use the same pedestrian graph and distance limit as ordinary route
            # confirmation, but keep the cursor's actual coordinates for playback.
            from .zero_key import parse_osm
            nodes, graph, _ = parse_osm(index.root)
            distance = min((meters(xy, hit[3]) for key,xy in nodes.items()
                            if key in graph and _within(xy, entry)), default=math.inf)
            if not math.isfinite(distance):
                raise ValueError(f"「{entry['city']}」内没有可步行路网，无法添加地图选点。")
            validate_pin_road_distance(name, distance)
    return entry, name, hit


def _same_endpoint(a, b):
    if a[2][1] == b[2][1] == "pin":
        return meters(a[2][3], b[2][3]) < 1
    return a[2][1:3] == b[2][1:3]


def _draw(endpoint, target, seconds):
    from .buildings_overlay import augment
    from .clients.osm import parse_osm_api_xml, parse_overpass
    from .iso_art import render
    from .modes.zero_key_text import _read_osm

    entry, name, (_, _, ident, (lon, lat), _) = endpoint
    cached = Path(entry["map_path"])
    osm, release = augment(parse_overpass(parse_osm_api_xml(_read_osm(cached))),
                           entry["city"], cached.parent, map_path=cached)
    # Draw a stationary shot of the real selected point, not a made-up route
    # segment. Zero distance is intentional and independently checked by history.
    plan = {"total_m": 0, "waypoints": [{"lon": lon, "lat": lat, "m": 0, "osm_node": ident}],
            "stops": [{"name": name, "route_node": ident, "arrival_m": 0}]}
    target.parent.mkdir(exist_ok=True, parents=True)
    render(plan, osm, seconds, entry["city"], target, building_release=release,
           downloaded_region=entry, require_tinyworlds=True)


def bake(request, progress, *, draw=_draw):
    if request.get("skip_confirmed") is not True:
        raise ValueError("请先确认回放顺序。")
    seconds = request.get("duration")
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or not 5 <= seconds <= 120:
        raise ValueError("请输入 5 到 120 秒的回放时长。")
    output = request.get("output_dir")
    if not isinstance(output, str) or not Path(output).is_absolute():
        raise ValueError("无法定位回放目录。")
    visual = request.get("visual_mode", "generic")
    if not isinstance(visual, str) or visual not in VISUAL_MODES:
        raise ValueError("请选择有效的过场动画。")
    root = cache_path(request)
    progress("map")
    selected = request.get("checkpoints", [request.get("origin"), request.get("destination")])
    if not isinstance(selected, list) or not 2 <= len(selected) <= MAX_STOPS:
        raise ValueError(f"请按顺序选择 2 到 {MAX_STOPS} 个地点。")
    endpoints = [_endpoint(root, point) for point in selected]
    if len({point[0]["id"] for point in endpoints}) < 2:
        raise ValueError("所有地点都在同一张地图，请用普通路线回放。")
    if any(_same_endpoint(a,b) for a,b in zip(endpoints,endpoints[1:])):
        raise ValueError("相邻的两个地点重复，请删除一个。")
    out = Path(output)
    # Preserve a full one-second cut and at least one second at each checkpoint.
    # With the history limit of 20 stages, 10 checkpoints yield at most 19.
    seconds = max(seconds, (len(endpoints) - 1) * CUT_SECONDS + len(endpoints))
    span = (seconds - (len(endpoints) - 1) * CUT_SECONDS) / len(endpoints)
    def hold(i, endpt, begin, end):
        rel = f"{2*i}/iso.json"
        draw(endpt, out/rel, end-begin)
        caption = "起点" if i == 0 else "终点" if i == len(endpoints)-1 else "第 %d 站" % (i+1)
        return {"kind": "map", "mode": "walking", "hold": True, "meters": 0, "scene": rel,
                "start": endpt[1], "end": endpt[1], "connection": "跨地区 · "+caption,
                "t0": begin, "t1": end,
                **({"pin": {"lon": endpt[2][3][0], "lat": endpt[2][3][1], "osm": str(endpt[2][2]),
                             "area": endpt[0]["city"]}} if endpt[2][1] == "pin" else {})}
    progress("render")
    legs = []
    t = 0.0
    for i, endpoint in enumerate(endpoints):
        terminal = i == len(endpoints)-1
        end = seconds if terminal else t+span
        legs.append(hold(i,endpoint,t,end))
        if not terminal:
            legs.append({"kind": "loading", "mode": "cross_region", "visual_mode": visual,
                         "start": endpoint[1], "end": endpoints[i+1][1],
                         "t0": end, "t1": end+CUT_SECONDS, "seconds": CUT_SECONDS})
            t = end+CUT_SECONDS
    result=out/"travel.json"
    temporary=result.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(
        {"kind": "travel", "city": "跨地区", "duration": seconds, "legs": legs}, ensure_ascii=False),
        encoding="utf-8")
    temporary.replace(result)
    return result
