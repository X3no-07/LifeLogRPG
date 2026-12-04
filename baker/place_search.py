"""Explicit online place lookup, and local-only suggestions for downloaded maps."""
import hashlib
import json
import math
import re
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from .download_regions import _atomic, bbox_at
from .zero_key import NATURE_LABELS, meters

PHOTON = "https://photon.komoot.io/api/"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "LifeLogRPG/places-1.0 (+https://github.com/X3no-07/LifeLogRPG)"
MAX_REPLY = 1_000_000
MAX_CACHED_AGE = 86400
CACHE_ROOT = "place-lookups-v2"
KINDS = {"N": "node", "W": "way", "R": "relation", "node": "node", "way": "way", "relation": "relation"}
PREFERRED = {"library", "square", "university", "school", "college", "restaurant", "park", "garden",
             "transport_station", "attraction", "landmark", "sports_centre", "shopping"}
NAME_CHARS = re.compile(r"[^\w\u3400-\u9fff ()（）·-]", re.UNICODE)


def _clean(value, limit=120):
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def _normalized(value):
    return "".join(ch for ch in unicodedata.normalize("NFKC", value).casefold() if ch.isalnum())


def search_terms(raw, region=""):
    """Return administrative scope and keyword, not one exact-name string."""
    query = _clean(unicodedata.normalize("NFKC", raw), 81) if isinstance(raw, str) else ""
    scope = _clean(region, 32)
    if scope == "全国":
        scope = ""
    first, sep, rest = query.partition(" ")
    if sep and re.fullmatch(r"[\u3400-\u9fff]{2,12}", first):
        # A separated Chinese region qualifier is explicit, even when the
        # dialog had a different automatically selected region.
        scope, query = first, rest
    elif scope:
        for term in (scope, scope.removesuffix("市")):
            if term and query.startswith(term) and len(query)-len(term)>=2:
                query=query[len(term):].lstrip(" ,，·")
                break
    return scope, query


def _scope_key(value):
    return _normalized(re.sub(r"[市区县]$", "", value.strip()))


def _numbers(values, count):
    if not isinstance(values, (list, tuple)) or len(values) != count:
        return None
    try:
        values = tuple(float(v) for v in values)
    except (TypeError, ValueError, OverflowError):
        return None
    return values if all(math.isfinite(v) for v in values) else None


def _in_service(lon, lat):
    return 73 <= lon <= 135.1 and 17.5 <= lat <= 54


def _extent(values, lon, lat):
    xyz = _numbers(values, 4)
    if xyz is None:
        return None
    x0, y0, x1, y1 = xyz
    w, e = sorted((x0, x1))
    s, n = sorted((y0, y1))
    if w < e and s < n and w <= lon <= e and s <= lat <= n and _in_service(w, s) and _in_service(e, n):
        return [w, s, e, n]
    return None


def _type_label(props):
    key=props.get("osm_key") or props.get("category") or props.get("class")
    value=props.get("osm_value") or props.get("type")
    if key in {"railway","public_transport"}:
        return "车站"
    return {"university":"大学","college":"学院","school":"学校","park":"公园","garden":"园林",
            "mall":"购物中心","island":"岛屿","square":"广场","attraction":"景点","museum":"博物馆","library":"图书馆",
            "restaurant":"餐厅","hospital":"医院","station":"车站","tram_stop":"车站",
            "bus_stop":"公交站","monument":"地标","memorial":"纪念地"}.get(value,"")


def _candidate(props, coords, bounds, provider):
    if not isinstance(props, dict):
        return None
    xy = _numbers(coords, 2)
    if xy is None or not _in_service(*xy):
        return None
    lon, lat = xy
    name = _clean(props.get("name"), 95)
    if not name:
        return None
    country = _clean(props.get("countrycode") or props.get("country_code"), 3).upper()
    if country and country not in {"CN", "HK", "MO", "TW"}:
        return None
    bounds = _extent(bounds, lon, lat)
    if bounds:
        w, s, e, n = bounds
        center = (w + e) / 2, (s + n) / 2
        # The downloader uses a rectangle around this centre; expand each side
        # enough to cover the chosen extent plus one short block of context.
        half_width = meters((w, center[1]), (e, center[1])) / 2
        half_height = meters((center[0], s), (center[0], n)) / 2
        wanted = max(half_width, half_height) / 1000 + .24
        radius = max(.6, min(2.0, math.ceil(wanted * 10) / 10))
        limited = wanted > 2
        # For a district/city-scale match, center the capped download on its
        # labeled center, not the middle of a potentially very large district.
        if limited:
            center = lon, lat
    else:
        center, radius, limited = (lon, lat), 1.0, False
    center = [round(v, 6) for v in center]
    area_name = NAME_CHARS.sub(" ", name).strip()[:22]
    if len(area_name) < 2 or area_name in {"上海", "杭州", "济宁", "西安"}:
        area_name = (area_name + "周边片区").strip()[:22]
    address = _clean(props.get("display_name"), 100)
    region_parts = list(dict.fromkeys(v for k in ("city","county","district","city_district","locality","municipality","state","town","village","suburb")
                                       if (v := _clean(props.get(k), 32))))
    district = " · ".join(region_parts)
    city = _clean(props.get("city") or props.get("municipality") or props.get("county"),32)
    osm_type = KINDS.get(props.get("osm_type"), "")
    osm_id = str(props.get("osm_id", ""))
    if not re.fullmatch(r"[0-9]{1,18}", osm_id):
        osm_type, osm_id = "", ""
    return {"name": name, "area_name": area_name, "district": district or address,
            "lon": center[0], "lat": center[1], "pin_lon": lon, "pin_lat": lat,
            "radius": radius, "extent": bounds, "limited": limited,
            "osm_type": osm_type, "osm_id": osm_id, "provider": provider, "type_label": _type_label(props),
            "region_parts":region_parts,"search_region":city,
            "admin": (props.get("osm_key") or props.get("category") or props.get("class")) in ("place","boundary")
                and (props.get("osm_value") or props.get("type")) in ("city","town","county","suburb","borough",
                    "city_district","municipality","village","state","province","administrative")}


def _query_json(url, params):
    request = urllib.request.Request(url + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                 "Accept-Language": "zh-CN,zh;q=0.9"})
    with urllib.request.urlopen(request, timeout=12) as response:
        raw = response.read(MAX_REPLY + 1)
    if len(raw) > MAX_REPLY:
        raise ValueError("地点服务响应过大。")
    return json.loads(raw)


def _photon(query, center=None):
    params = {"q": query, "limit": 40}
    if center:
        params.update(lon=center[0],lat=center[1],zoom=10,location_bias_scale=.2)
    obj = _query_json(PHOTON, params)
    if not isinstance(obj, dict) or not isinstance(obj.get("features"), list):
        raise ValueError("地图搜索返回格式异常。")
    out = []
    for feature in obj["features"][:40]:
        if not isinstance(feature, dict):
            continue
        props, geometry = feature.get("properties"), feature.get("geometry")
        if not isinstance(props, dict) or not isinstance(geometry, dict) or geometry.get("type") != "Point":
            continue
        candidate = _candidate(props, geometry.get("coordinates"), props.get("extent"), "Photon / OSM")
        if candidate:
            out.append(candidate)
    return out


def _nominatim(query, cache):
    # Public Nominatim is only a fallback for a submitted query; never autocomplete.
    # The desktop also persists full results so the same query does not keep hitting either endpoint.
    gate = cache / "nominatim-last"
    try:
        if gate.is_file() and time.time() - gate.stat().st_mtime < 1.2:
            return []
        gate.touch()
    except OSError:
        return []
    obj = _query_json(NOMINATIM, {"q": query, "format": "jsonv2", "limit": 12,
                                 "countrycodes": "cn", "addressdetails": 1})
    if not isinstance(obj, list):
        raise ValueError("备用地图搜索返回格式异常。")
    out = []
    for item in obj[:12]:
        if not isinstance(item, dict):
            continue
        addr = item.get("address") if isinstance(item.get("address"), dict) else {}
        b = _numbers(item.get("boundingbox"), 4)
        extent = [b[2], b[0], b[3], b[1]] if b else None
        candidate = _candidate({**addr, **item}, [item.get("lon"), item.get("lat")], extent, "Nominatim / OSM")
        if candidate:
            out.append(candidate)
    return out


def _in_region(candidate, scope):
    wanted=_scope_key(scope)
    nested=candidate.get("region_parts",())
    if not nested:
        # Providers sometimes omit separate hierarchy fields while supplying
        # a tokenized address (never infer a region from the POI's name).
        nested=re.split(r"[,，·]",candidate.get("district",""))
    if wanted in {_scope_key(k) for k in nested}:
        return True
    pairs=[_scope_key(k) for k in nested]
    return any(a+b==wanted for a in pairs for b in pairs if a!=b)


def _rank(query, candidates, center=None):
    needle = _normalized(query)
    def priority(candidate):
        name = _normalized(candidate["name"])
        exact = name == needle
        related = needle in name
        # Keep qualified instances of the requested site (for example multiple
        # campus results) ahead of unrelated landmarks returned by fuzzy search.
        campus = related and "校区" in name and candidate["osm_type"] != "node"
        distance = meters(center,(candidate["lon"],candidate["lat"])) if center else 0
        kind = candidate.get("type_label")
        # On a selected map, an unrelated exact name far away must not outrank
        # a nearby prefix match. A mall/tourist destination outranks a namesake
        # bus stop in the same city.
        return distance>35_000, not exact, not campus, not related, not name.startswith(needle), kind=="公交站", kind!="购物中心", distance, len(name)
    seen, ranked = set(), []
    for c in sorted(candidates, key=priority):
        key = (c["osm_type"], c["osm_id"]) if c["osm_id"] else (c["name"], c["lon"], c["lat"])
        if key not in seen:
            ranked.append(c)
            seen.add(key)
    return ranked[:12]


def find_places(raw, root, region="", center=None):
    scope,keyword = search_terms(raw,region)
    if not 2<=len(keyword)<=80 or not _normalized(keyword):
        raise ValueError("请输入 2–80 字的地点、地址或校区名。")
    center=_numbers(center,2)
    if center and not _in_service(*center):
        center=None
    raw_text = _clean(unicodedata.normalize("NFKC", raw),81)
    first,sep,_=raw_text.partition(" ")
    inferred=bool(sep and first==scope and scope!=region)
    if region=="全国":
        center=None
    elif center:
        center=tuple(round(v,3) for v in center)
    query = scope+" "+keyword if scope else keyword
    cache = Path(root) / CACHE_ROOT
    cache.mkdir(parents=True, exist_ok=True)
    key = json.dumps([scope,keyword,center],ensure_ascii=False)
    file = cache / (hashlib.sha256(key.encode("utf-8")).hexdigest() + ".json")
    def scoped(rows, selected):
        return [r for r in rows if not selected or _in_region(r,selected)]
    try:
        if file.stat().st_size < 60_000 and time.time() - file.stat().st_mtime < MAX_CACHED_AGE:
            obj = json.loads(file.read_text(encoding="utf-8"))
            if isinstance(obj,dict) and isinstance(obj.get("candidates"),list):
                return {**obj,"cached":True}
    except (OSError, ValueError):
        pass
    photon_failed = fallback_failed = False
    try:
        out=scoped(_photon(query, None if scope else center),scope)
        if not out and scope and (center or region not in ("","全国")):
            # Geocoders can reject a short fragment concatenated with a city.
            # Use the map center, or look up the user's explicit region, then
            # keep the biased prefix matches strictly inside that region.
            bias=center
            if bias is None:
                admins=_photon(scope)
                admin=next((p for p in admins if p.get("admin") and
                            _scope_key(p["name"])==_scope_key(scope)),None)
                if admin:
                    bias=(admin["pin_lon"],admin["pin_lat"])
            if bias:
                out=scoped(_photon(keyword,bias),scope)
    except (OSError, ValueError):
        photon_failed, out = True, []
    if not out:
        try:
            fallback = _nominatim(query,cache)
            out=scoped(fallback,scope)
        except (OSError, ValueError):
            fallback_failed=True
    if not out and inferred:
        # Natural multiword addresses/campus names need not begin with a
        # city. Undo only the inferred scope, never a dedicated field.
        base_scope = "" if region=="全国" else _clean(region,32)
        try:
            out=scoped(_photon(raw_text,center),base_scope)
        except (OSError, ValueError):
            photon_failed=True
        if not out and not fallback_failed:
            # The Nominatim call above already requested this exact string.
            out=scoped(fallback,base_scope)
        if out:
            scope,keyword=base_scope,raw_text
    if not out and (photon_failed or fallback_failed):
        raise ValueError("在线地点搜索没有返回结果。请检查网络、换更完整的地名，或使用手动坐标。")
    out=_rank(keyword,out,center)
    if scope:
        for result in out:
            admin=result.get("search_region") or scope
            pure=admin.removesuffix("市")
            if pure and not result["area_name"].startswith(pure):
                result["area_name"]=(pure+result["area_name"])[:22]
    if out:
        _atomic(file,json.dumps({"candidates":out,"search_region":scope},ensure_ascii=False).encode("utf-8"))
        try:
            old=sorted(cache.glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True)
            for expired in old[200:]:
                expired.unlink(missing_ok=True)
        except OSError:
            pass
    return {"candidates":out,"cached":False,"search_region":scope}


def focus_path(map_path):
    return map_path.with_name(map_path.name.removesuffix(".osm.gz") + ".focus.json")


def save_focus(root, entry, selected):
    if not isinstance(selected, dict) or not isinstance(entry, dict):
        return
    ident, kind, osm_id = entry.get("id", ""), selected.get("osm_type"), selected.get("osm_id")
    if not re.fullmatch(r"pack-[0-9a-f]{14}", ident):
        return
    details = {"search_region":_clean(selected.get("search_region"),32)}
    if kind in ("node","way","relation") and isinstance(osm_id,str) and re.fullmatch(r"[0-9]{1,18}",osm_id):
        details.update(kind=kind,osm=osm_id)
    if not details["search_region"] and "kind" not in details:
        return
    path = Path(root) / "regions" / (ident + ".osm.gz")
    # Re-downloading the same pack from manual coordinates must not erase
    # an already confirmed footprint or city.
    if path.is_file():
        try:
            try:
                previous=focus_path(path)
                current=json.loads(previous.read_text(encoding="utf-8")) if previous.stat().st_size<1000 else {}
            except (OSError, ValueError):
                current={}
            if isinstance(current,dict):
                for k in ("kind","osm","search_region"):
                    if not details.get(k) and isinstance(current.get(k),str):
                        details[k]=current[k]
            _atomic(focus_path(path),json.dumps(details,ensure_ascii=False).encode("utf-8"))
        except OSError:
            pass


def _join_rings(paths):
    todo = [r for r in paths if len(r) >= 2]
    while todo:
        r = todo.pop()
        while r[0] != r[-1]:
            found = False
            for i, nxt in enumerate(todo):
                if r[-1] in (nxt[0], nxt[-1]):
                    r = r + (nxt[1:] if nxt[0] == r[-1] else nxt[::-1][1:])
                elif r[0] in (nxt[0], nxt[-1]):
                    r = (nxt[:-1] if nxt[-1] == r[0] else nxt[::-1][:-1]) + r
                else:
                    continue
                todo.pop(i)
                found = True
                break
            if not found:
                break
        if len(r) >= 4 and r[0] == r[-1]:
            yield r


def _rings(index, map_path):
    path = focus_path(map_path)
    try:
        if index.root is None or path.stat().st_size > 500:
            return None
        focus = json.loads(path.read_text(encoding="utf-8"))
        kind, ident = focus["kind"], focus["osm"]
        if kind not in ("way", "relation") or not re.fullmatch("[0-9]{1,18}", ident):
            return None
    except (OSError, ValueError, TypeError, KeyError):
        return None
    target = index.root.find(f"{kind}[@id='{ident}']")
    if target is None:
        return None
    members = [(ident, "outer")] if kind == "way" else [
        (m.get("ref"), m.get("role") or "outer") for m in target.findall("member") if m.get("type") == "way"
    ]
    if not members or len(members) > 2000:
        return None
    by_id = {w.get("id"): w for w in index.root.findall("way")}
    paths = {"outer": [], "inner": []}
    for wayid, role in members:
        if role not in paths:
            continue
        if wayid not in by_id:
            return None
        nodeids = [int(nd.get("ref")) for nd in by_id[wayid].findall("nd")]
        if not nodeids or any(n not in index.nodes for n in nodeids):
            return None
        paths[role].append(nodeids)
    result = {role: [[index.nodes[n] for n in ring] for ring in _join_rings(lines)]
              for role, lines in paths.items()}
    return {**result, "focus": (kind, int(ident))} if result["outer"] else None


def _inside_ring(point, ring):
    lon, lat = point
    result = False
    for (a, b), (c, d) in zip(ring, ring[1:]):
        if (b > lat) != (d > lat) and lon < a + (c - a) * (lat - b) / (d - b):
            result = not result
    return result


# Prioritize distinctive map features, then parks/small water features. This is not footfall data.
DISTINCT_NATURE = set(NATURE_LABELS) - {"park", "garden", "pond", "water"}
CATEGORY_LABELS = {**NATURE_LABELS, "university": "大学", "college": "学院", "school": "学校",
                   "restaurant": "餐厅", "cafe": "咖啡馆", "square": "广场", "library": "图书馆",
                   "transport_station": "车站", "bus_stop": "公交站", "attraction": "景点",
                   "viewpoint": "观景点", "museum": "博物馆", "shopping": "购物中心"}

def region_for_map(index, map_path):
    f=focus_path(map_path)
    try:
        if f.stat().st_size<1000:
            region=_clean(json.loads(f.read_text(encoding="utf-8")).get("search_region"),32)
            if region:
                return region
    except (OSError,ValueError,AttributeError):
        pass
    if index.root is not None:
        names=Counter(_clean(el.get("v"),32) for el in index.root.iter("tag") if el.get("k")=="addr:city")
        names.pop("",None)
        if names and (best:=names.most_common(1)[0])[1] >= sum(names.values())*.7:
            return best[0]
    return ""


def local_places(index, map_path, *, whole_index=False):
    root = getattr(index, "root", None)
    if root is None:  # The optional Shanghai's full-city DB is not a small downloaded area.
        return {"places": [], "bounded": False}
    area = root.find("bounds")
    bounds = _numbers([area.get(k) for k in ("minlon", "minlat", "maxlon", "maxlat")], 4) if area is not None else None
    if not bounds or not (bounds[0] < bounds[2] and bounds[1] < bounds[3]):
        return {"places": [], "bounded": False}
    polygon = _rings(index, map_path)
    center = ((bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2)
    out, seen = [], set()
    from .route_review import _choice
    # Prefer CJK keys on duplicate names; the exact (name, OSM identity) is kept for route review.
    keys = sorted(index.names, key=lambda n: (not bool(re.search("[\u3400-\u9fff]", n)), len(n), n))
    for name in keys:
        for source in index.names[name]:
            _, kind, ident, point, category = source
            if (kind, ident) in seen:
                continue
            if not (bounds[0] <= point[0] <= bounds[2] and bounds[1] <= point[1] <= bounds[3]):
                continue
            if polygon and (kind, ident) == polygon["focus"] and category == "university":
                continue
            seen.add((kind, ident))
            scope = "区域内"
            if polygon:
                inside = any(_inside_ring(point, r) for r in polygon["outer"]) and not any(
                    _inside_ring(point, r) for r in polygon["inner"])
                scope = "校内/边界内" if inside else "附近"
            distance = round(meters(center, point))
            out.append({**_choice(name, source), "scope": scope, "distance": distance,
                        "featured_nature": category in NATURE_LABELS,
                        "category_label": CATEGORY_LABELS.get(category, "")})

    def priority(p):
        category = p["category"]
        return (0 if category in DISTINCT_NATURE else 1 if p["featured_nature"] else
                2 if category in PREFERRED else 3, p["distance"], p["name"], p["osm"])

    out.sort(key=priority)
    # Leave room for nearby results even if the selected site has many named amenities.
    if polygon and not whole_index:
        inside = [p for p in out if p["scope"] != "附近"][:180]
        nearby = [p for p in out if p["scope"] == "附近"][:140]
        out = sorted(inside + nearby, key=priority)
    return {"places": out[:12000 if whole_index else 320], "bounded": bool(polygon)}
