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
        elif obj.tag == "relation":
            geom = [
                nodes[n]
                for m in obj.findall("member")
                if m.get("type") == "way" and m.get("role") in ("outer", "")
                for n in way_ref.get(int(m.get("ref")), [])
                if n in nodes
            ]
        if not geom:
            continue
        tourism = t.get("tourism")
        if (
            tourism
            in ("attraction", "museum", "viewpoint", "gallery", "zoo", "theme_park")
            or t.get("leisure") == "park"
            or t.get("historic")
        ):
            score = (
                5
                if tourism == "viewpoint" and obj.tag == "node"
                else 4
                if tourism
                else 3
            )
            center = tuple(sum(v) / len(geom) for v in zip(*geom))
            for name in {t.get("name", ""), t.get("name:zh", "")}:
                if len(name) >= 2:
                    names[name].append(
                        (
                            score,
                            obj.tag,
                            ident,
                            center,
                            tourism or t.get("leisure") or t.get("historic"),
                        )
                    )
    return nodes, graph, names


def match(diary, names):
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
        source = ranked[0]
        if any(v[0] == source[0] and meters(v[3], source[3]) > 150 for v in ranked[1:]):
            raise ValueError(
                f"地图里有多个相隔较远的「{key}」，请缩小区域或使用完整地名"
            )
        if not hits or hits[-1][0] != key:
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


def plan_diary(diary: str, osm_xml: str) -> dict:
    """Match mapped attractions then route on actual pedestrian edges; no external clients."""
    nodes, g, names = parse_osm(ET.fromstring(osm_xml))
    hits = match(diary, names)
    if len(hits) < 2:
        raise ValueError("至少要有两个能在本地地图字典里确认的景点")
    if not g:
        raise ValueError("地图没有可步行路网")
    stops = []
    for name, (_, kind, id, center, category) in hits:
        nearest = min(g, key=lambda n: meters(nodes[n], center))
        gap = meters(nodes[nearest], center)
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
