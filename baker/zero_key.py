"""No-network diary matcher and pedestrian pathfinder, using a downloaded OSM XML extract."""

import heapq
import math
import xml.etree.ElementTree as ET
from collections import defaultdict


WALKABLE = {
    "footway",
    "pedestrian",
    "path",
    "steps",
    "living_street",
    "residential",
    "service",
    "unclassified",
    "cycleway",
    "track",
    "secondary",
    "tertiary",
    "primary",
}
DONT = {"no", "private", "customers", "permit"}


def meters(a, b):
    return math.hypot(
        (a[0] - b[0]) * 111195 * math.cos(math.radians((a[1] + b[1]) / 2)),
        (a[1] - b[1]) * 111195,
    )


def tags(e):
    return {t.get("k"): t.get("v") for t in e.findall("tag")}


NATURE_LABELS = {
    "archipelago": "群岛", "island": "岛屿", "islet": "小岛", "peak": "山峰", "hill": "丘陵",
    "ridge": "山脊", "mountain_range": "山脉", "saddle": "鞍部", "volcano": "火山",
    "lake": "湖泊", "reservoir": "水库", "pond": "池塘", "lagoon": "潟湖", "water": "水域",
    "park": "公园", "garden": "花园", "nature_reserve": "自然保护区", "national_park": "国家公园",
    "bay": "海湾", "beach": "海滩", "cape": "海角", "peninsula": "半岛",
}


def nature_category(t):
    """Classify a real OSM tag or attribute, never a guessed category based on its name."""
    place, natural = t.get("place"), t.get("natural")
    if place in {"archipelago", "island", "islet"}:
        return place
    if natural in {"peak", "hill", "ridge", "mountain_range", "saddle", "volcano",
                   "lake", "bay", "beach", "cape", "peninsula"}:
        return natural
    if natural == "arete":
        return "ridge"
    if t.get("boundary") == "national_park":
        return "national_park"
    if t.get("leisure") in {"park", "garden", "nature_reserve"}:
        return t["leisure"]
    if t.get("landuse") == "reservoir":
        return "reservoir"
    if natural == "water" and t.get("water") not in {
        "river", "canal", "stream", "ditch", "drain", "basin", "wastewater", "sewage"
    }:
        water = t.get("water")
        return water if water in {"lake", "reservoir", "pond", "lagoon"} else "water"
    return None


def poi_names(t, kind):
    """Index named, mappable places; keep transport distinct from residential areas."""
    tourism=t.get("tourism","")
    leisure=t.get("leisure","")
    historic=t.get("historic","")
    amenity=t.get("amenity","")
    place=t.get("place","")
    building=t.get("building","")
    shop=t.get("shop","")
    railway=t.get("railway","")
    public_transport=t.get("public_transport","")
    scenic=tourism in {"attraction","museum","viewpoint","gallery","zoo","theme_park"}
    natural_kind=nature_category(t)
    if natural_kind:
        category,score=natural_kind,4
    elif scenic:
        category=tourism
        score=5 if tourism=="viewpoint" and kind=="node" else 4
    elif leisure in {"park","garden"} or historic or place=="square" or amenity in {"arts_centre","theatre","library","place_of_worship"}:
        category=leisure if leisure in {"park","garden"} else historic or place or amenity
        score=3
    elif t.get("highway")=="bus_stop" or (public_transport=="platform" and t.get("bus")=="yes"):
        category,score="bus_stop",2
    elif railway in {"station","halt","subway_entrance","tram_stop"} or public_transport=="station" or amenity=="bus_station":
        category,score="transport_station",3
    elif t.get("landuse")=="residential" or building in {"residential","apartments","dormitory"}:
        category,score="residential",4
    elif shop in {"mall","department_store","supermarket"} or building in {"retail","supermarket"}:
        category,score="shopping",4
    elif building in {"commercial","office"} or bool(t.get("office")):
        category,score="commercial",3
    elif shop not in {"","vacant","no","yes"}:
        category,score="shop",2
    elif amenity in {"hospital","clinic","school","college","university","restaurant","cafe","pharmacy","bank","post_office","community_centre"}:
        category,score=amenity,3
    else:
        return
    names={t.get(k,"").strip() for k in ("name","name:zh","name:zh-Hans","official_name","short_name")}
    names.update(part.strip() for part in t.get("alt_name","").split(";"))
    for name in sorted(names):
        if 2<=len(name)<=60:
            yield name,score,category


def parse_osm(root):
    if root.tag != "osm":
        raise ValueError("输入不是 OSM XML")
    nodes = {
        int(n.get("id")): (float(n.get("lon")), float(n.get("lat")))
        for n in root.findall("node")
    }
    way_ref = {
        int(w.get("id")): [int(n.get("ref")) for n in w.findall("nd")]
        for w in root.findall("way")
    }
    relations = {int(r.get("id")): r for r in root.findall("relation")}

    def relation_geometry(obj, include_members=False, seen=None, depth=0):
        """A group can have named island nodes or nested member relations, not only outer ways."""
        seen = set() if seen is None else seen
        ident = int(obj.get("id"))
        if ident in seen or depth >= 6 or len(seen) >= 128:
            return
        seen.add(ident)
        for m in obj.iterfind("member"):
            if m.get("role") in {"inner", "label", "admin_centre"}:
                continue
            ref = int(m.get("ref"))
            kind = m.get("type")
            if kind == "way" and (include_members or m.get("role") in {"outer", ""}):
                yield from (nodes[n] for n in way_ref.get(ref, ()) if n in nodes)
            elif include_members and kind == "node" and ref in nodes:
                yield nodes[ref]
            elif include_members and kind == "relation" and ref in relations:
                yield from relation_geometry(relations[ref], True, seen, depth + 1)

    blocked = set()
    for n in root.findall("node"):
        t = tags(n)
        if t.get("barrier") and (
            t.get("foot") in DONT
            or (
                t.get("access") in DONT
                and t.get("foot") not in ("yes", "designated", "permissive")
            )
        ):
            blocked.add(int(n.get("id")))
    graph = defaultdict(dict)
    names = defaultdict(list)
    for obj in root:
        t = tags(obj)
        ident = int(obj.get("id", "0"))
        geom = []
        if obj.tag == "node":
            geom = [nodes[ident]]
        elif obj.tag == "way":
            refs = way_ref[ident]
            geom = [nodes[n] for n in refs if n in nodes]
            kind = t.get("highway")
            if (
                kind in WALKABLE
                and t.get("foot") not in DONT
                and (
                    t.get("access") not in DONT
                    or t.get("foot") in ("yes", "designated", "permissive")
                )
            ):
                factor = 1.3 if kind in ("primary", "secondary", "tertiary") else 1.0
                for a, b in zip(refs, refs[1:]):
                    if (
                        a not in nodes
                        or b not in nodes
                        or a in blocked
                        or b in blocked
                        or a == b
                    ):
                        continue
                    length = meters(nodes[a], nodes[b])
                    if length <= 0:
                        continue
                    for u, v in [(a, b), (b, a)]:
                        old = graph[u].get(v)
                        if not old or length * factor < old[0]:
                            graph[u][v] = (length * factor, length, ident)
        elif obj.tag == "relation" and any(poi_names(t, obj.tag)):
            geom = list(relation_geometry(obj, bool(nature_category(t))))
        if not geom:
            continue
        center = tuple(sum(v) / len(geom) for v in zip(*geom))
        for name, score, category in poi_names(t, obj.tag):
            names[name].append((score, obj.tag, ident, center, category))
    return nodes, graph, names


def match(diary, names, *, ambiguities=None):
    hits = []
    pos = 0
    by_first = defaultdict(list)
    for name in names:
        by_first[name[0]].append(name)
    while pos < len(diary):
        options = [
            key for key in by_first.get(diary[pos], ()) if diary.startswith(key, pos)
        ]
        if not options:
            pos += 1
            continue
        key = max(options, key=len)
        ranked = sorted(names[key], key=lambda x: (-x[0], x[2]))
        suffix = diary[pos+len(key):]
        wants_station = suffix.startswith(("公交站","公交车站","地铁站","车站","火车站")) or key.endswith(("公交站","公交站点"))
        wants_residence = suffix.startswith(("小区","住宅区","住宅小区","社区")) or key.endswith(("小区","住宅区","住宅小区"))
        if wants_station:
            ranked = [v for v in ranked if v[4] in ("bus_stop","transport_station")]
        elif wants_residence:
            ranked = [v for v in ranked if v[4] in ("residential","user_pin")]
        elif suffix.startswith(("步行街","街道","道路")) or diary[max(0,pos-2):pos].endswith(("沿","沿着")):
            ranked = [v for v in ranked if v[4] not in ("bus_stop","transport_station")]
        if not ranked:
            pos += len(key)
            continue
        source = ranked[0]
        if any(v[0] == source[0] and meters(v[3], source[3]) > 150 for v in ranked[1:]):
            if ambiguities is None:
                raise ValueError(f"地图里有多个相隔较远的「{key}」，请缩小区域或使用完整地名")
            if key not in ambiguities:
                ambiguities.append(key)
            pos += len(key)
            continue
        if not hits or (hits[-1][0]!=key and hits[-1][1][1:3]!=source[1:3]):
            hits.append((key, source))
        pos += len(key)
    return hits


def shortest(g, nodes, a, b):
    cost = {a: 0}
    prev = {}
    q = [(meters(nodes[a], nodes[b]), 0, a)]
    while q:
        _, d, p = heapq.heappop(q)
        if d != cost.get(p):
            continue
        if p == b:
            chain = [b]
            while chain[-1] != a:
                chain.append(prev[chain[-1]])
            return chain[::-1]
        for k, (weight, _, _) in g[p].items():
            nd = d + weight
            if nd < cost.get(k, math.inf):
                cost[k] = nd
                prev[k] = p
                heapq.heappush(q, (nd + meters(nodes[k], nodes[b]), nd, k))
    raise ValueError("两个景点之间没有连通的步行路径，未使用直线回退")


def validate_pin_road_distance(name, distance):
    """Use the same mapped-road limit for diary and cross-region pins."""
    if distance > 85:
        raise ValueError(f"「{name}」离最近可步行道路 {distance:.0f} 米，请把选点移到门口附近的道路。")


def plan_diary(diary: str, osm_xml: str, *, matched=None) -> dict:
    """Match mapped attractions then route on actual pedestrian edges; no external clients."""
    nodes, g, names = parse_osm(ET.fromstring(osm_xml) if isinstance(osm_xml, str) else osm_xml)
    hits = matched if matched is not None else match(diary, names)
    if len(hits) < 2:
        raise ValueError("至少要有两个能在本地地图字典里确认的景点")
    if not g:
        raise ValueError("地图没有可步行路网")
    stops = []
    road_ids = {hit[1][2] for hit in hits if hit[1][1] == "road"}
    road_nodes = defaultdict(set)
    if road_ids:
        for origin, edges in g.items():
            for dest, (_, _, wayid) in edges.items():
                if wayid in road_ids:
                    road_nodes[wayid].update((origin, dest))
    for name, (_, kind, id, center, category) in hits:
        if kind == "road":
            choices = road_nodes[id]
            if not choices:
                raise ValueError(f"「{name}」所选路段没有连通的可步行节点，请选其他路段。")
            nearest = min(choices, key=lambda n: (meters(nodes[n], center), n))
        else:
            nearest = min(g, key=lambda n: (meters(nodes[n], center), n))
        if (stops and kind in ("way", "relation") and stops[-1]["osm_kind"] in ("way", "relation")
                and nearest == stops[-1]["route_node"] and id != stops[-1]["osm_id"]):
            # Large adjacent areas can share the nearest crossing; use a different
            # nearby, connected node when their mapped centers are genuinely distinct.
            if meters(stops[-1]["location"], center) >= 15:
                options = sorted(
                    ((meters(nodes[n], center), n) for n in g
                     if n != nearest and meters(nodes[n], nodes[nearest]) <= 110),
                )[:12]
                for delta, other in options:
                    if delta > 110 or meters(nodes[other],nodes[nearest]) < 9:
                        continue
                    try:
                        shortest(g, nodes, nearest, other)
                    except ValueError:
                        continue
                    nearest = other
                    break
        gap = meters(nodes[nearest], center)
        if kind == "pin":
            validate_pin_road_distance(name, gap)
        if gap > 150:
            raise ValueError(
                f"「{name}」距离最近可步行路网 {gap:.0f} 米，请检查地图范围"
            )
        stops.append(
            dict(
                name=name,
                osm_kind=kind,
                osm_id=id,
                category=category,
                location=center,
                route_node=nearest,
                gap_m=round(gap, 1),
            )
        )
    path = []
    dist = 0
    stats = []
    stops[0]["arrival_m"] = 0.0
    for start, end in zip(stops, stops[1:]):
        if start["route_node"] == end["route_node"]:
            raise ValueError(f"「{start['name']}」和「{end['name']}」匹配到同一个路点")
        chain = shortest(g, nodes, start["route_node"], end["route_node"])
        before = dist
        edges = []
        for i, n in enumerate(chain):
            if i:
                _, length, w = g[chain[i - 1]][n]
                dist += length
                edges.append(w)
            if not path or n != path[-1]["osm_node"]:
                path.append(
                    dict(lon=nodes[n][0], lat=nodes[n][1], m=round(dist, 3), osm_node=n)
                )
        end["arrival_m"] = round(dist, 3)
        stats.append(
            dict(
                start=start["name"],
                end=end["name"],
                meters=round(dist - before),
                osm_edges=len(edges),
                unique_osm_ways=len(set(edges)),
            )
        )
    if dist <= 0 or not all(b["m"] > a["m"] for a, b in zip(path, path[1:])):
        raise ValueError("路径缺少有效步行距离，或多个景点定位到同一个路点")
    return dict(
        api_keys_used=0,
        stops=stops,
        segments=stats,
        total_m=round(dist),
        waypoints=path,
    )
