"""Build a reusable bounding-box Overture overlay; OSM still owns routes and places."""
import gzip
import json
import math
import re
import sys
import tempfile
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from .clients.osm import parse_osm_api_xml, parse_overpass

CATALOG = "https://stac.overturemaps.org"
RELEASE = re.compile(r"\d{4}-\d{2}-\d{2}\.\d+")
HOST = "overturemaps-us-west-2.s3.us-west-2.amazonaws.com"
MAX_ROWS = 24000
MAX_PACKED = 10_000_000
MAX_LAYER_JSON = 48_000_000
MAX_INDEX = 2_000_000
MAX_FILES = 6
MAX_GEOMETRY = 200_000
AGENT = "LifeLogRPG/regions-0.1 (https://github.com/X3no-07/LifeLogRPG)"


def _get(url, maximum):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=18) as response:
                raw = response.read(maximum + 1)
            break
        except urllib.error.HTTPError as exc:
            if attempt or exc.code not in (408,429,500,502,503,504):
                raise
        except OSError:
            if attempt:
                raise
    if not raw or len(raw) > maximum:
        raise ValueError("Overture 目录为空或超过大小限制。")
    return raw


def _connection():
    import duckdb
    conn = duckdb.connect(":memory:")
    try:
        conn.execute("SET autoinstall_known_extensions=false; SET autoload_known_extensions=false; "
                     "SET enable_geoparquet_conversion=false; SET threads=2; SET memory_limit='160MB'")
        ext = Path(__file__).resolve().parent.parent / "duckdb" / "httpfs.duckdb_extension"
        if getattr(sys, "frozen", False):
            ext = Path(sys._MEIPASS) / "overture_runtime" / "httpfs.duckdb_extension"
        if ext.is_file():
            # DuckDB LOAD does not take SQL parameters, so quote the local installed path.
            conn.execute("LOAD '" + str(ext).replace("'", "''") + "'")
        else:
            conn.execute("LOAD httpfs")
        # Retry from the launcher instead of leaving a stalled download running for minutes.
        conn.execute("SET http_timeout=12; SET http_retries=0; SET http_keep_alive=true; SET auto_fallback_to_full_download=false")
        return conn
    except BaseException:
        conn.close()
        raise


def _validated_urls(rows, release, *, water=False):
    links = []
    layer = "theme=base/type=water" if water else "theme=buildings/type=building"
    prefix = f"/release/{release}/{layer}/"
    for (url,) in rows:
        if not isinstance(url, str):
            raise ValueError("Overture 目录缺少建筑数据链接。")
        p = urlparse(url)
        if (p.scheme != "https" or p.netloc != HOST or p.query or p.fragment
                or not p.path.startswith(prefix)
                or not re.fullmatch(r"[a-zA-Z0-9._-]+\.parquet", p.path.removeprefix(prefix))):
            raise ValueError("Overture 目录中的建筑数据链接无效。")
        links.append(url)
    if len(set(links)) > MAX_FILES:
        raise ValueError("Overture 需要读取的建筑分片过多，请缩小范围。")
    return sorted(set(links))


def source_rows(bounds, release=None):
    if release is None:
        release = json.loads(_get(f"{CATALOG}/catalog.json", 250_000)).get("latest")
    if not isinstance(release, str) or not RELEASE.fullmatch(release):
        raise ValueError("Overture 目录未给出有效的发行版本。")
    index = _get(f"{CATALOG}/{release}/collections.parquet", MAX_INDEX)
    w,s,e,n = bounds
    # 150 KB regional file index avoids checking hundreds of global Parquet footers.
    with tempfile.TemporaryDirectory(prefix="lifelog-overture-") as tmp, _connection() as conn:
        path = Path(tmp) / "items.parquet"
        path.write_bytes(index)
        where = "bbox.xmin <= ? AND bbox.xmax >= ? AND bbox.ymin <= ? AND bbox.ymax >= ?"
        if not conn.execute("SELECT 1 FROM read_parquet(?) WHERE collection='building' LIMIT 1",
                            [str(path)]).fetchone():
            raise ValueError("Overture 目录不包含建筑数据。")
        candidates = conn.execute(
            f"SELECT assets.aws.href FROM read_parquet(?) WHERE collection='building' AND {where} LIMIT ?",
            [str(path),e,w,n,s,MAX_FILES+1]).fetchall()
        urls = _validated_urls(candidates, release)
        if not urls:
            return release, []
        records = conn.execute(
            "SELECT id, CASE WHEN octet_length(geometry) <= ? THEN geometry ELSE NULL END, "
            "height,num_floors,names.primary,list_transform(sources, lambda x: x.dataset) "
            f"FROM read_parquet(?) WHERE {where} LIMIT ?",
            [MAX_GEOMETRY,urls,e,w,n,s,MAX_ROWS+1]).fetchall()
    if len(records)>MAX_ROWS or any(row[1] is None for row in records):
        raise ValueError("Overture 轮廓过多或单个轮廓过大，请缩小范围。")
    return release, [dict(zip(("id","wkb","height","num_floors","name","datasets"),r)) for r in records]


def _number(value, low, high):
    return value if type(value) in (int,float) and math.isfinite(value) and low<=value<=high else None


def _polygons(g):
    if g.geom_type == "Polygon":
        yield g
    elif hasattr(g, "geoms"):
        for part in g.geoms:
            yield from _polygons(part)


def build_layer(xml, bounds, release, rows):
    from shapely import from_wkb, make_valid
    from shapely.geometry import Polygon, box, shape
    from shapely.strtree import STRtree

    if not isinstance(release,str) or not RELEASE.fullmatch(release):
        raise ValueError("Overture 发行版本无效。")
    area = box(*bounds)
    original = parse_overpass(parse_osm_api_xml(xml.decode("utf-8")))["buildings"]
    known = [p for row in original if len(row["nodes"])>=4 and
             (p:=make_valid(Polygon(row["nodes"],row.get("holes",[])))).area>0]
    tree = STRtree(known)
    additions, seen, datasets = [], set(), Counter()
    total = 0

    def ring(r):
        return [[round(x,7),round(y,7)] for x,y in r.coords]

    for i,row in enumerate(rows):
        if i >= MAX_ROWS:
            raise ValueError("Overture 轮廓过多，请缩小范围。")
        g = from_wkb(row["wkb"]) if "wkb" in row else shape(row["geometry"])
        geom = make_valid(g).intersection(area)
        for p in _polygons(geom):
            if p.area < 1e-10:
                continue
            total += 1
            if total > MAX_ROWS:
                raise ValueError("Overture 轮廓过多，请缩小范围。")
            if any(p.intersection(known[int(idx)]).area>p.area*.15 for idx in tree.query(p)):
                continue
            p = p.simplify(.000002,preserve_topology=True).normalize()
            if p.is_empty or p.wkb in seen:
                continue
            seen.add(p.wkb)
            h = _number(row.get("height"), .1, 1000)
            floors = _number(row.get("num_floors"), 1, 250)
            if floors is not None and floors != int(floors):
                floors = None
            labels=sorted({v for v in (row.get("datasets") or []) if isinstance(v,str) and len(v)<=160})
            datasets.update(labels)
            additions.append({"nodes":ring(p.exterior),"holes":[ring(r) for r in p.interiors],
                              "id":str(row["id"]),"name":row.get("name") or "","source":"Overture",
                              "height_m":h,"levels":int(floors) if floors is not None else None,
                              "overture_datasets":labels})
    stats={"candidate_footprints":total,"new_footprints":len(additions),
           "with_height_or_floors":sum(bool(r["height_m"] or r["levels"]) for r in additions)}
    return {"source":"Overture Maps Foundation","release":release,"version":1,
            "bbox":list(bounds),"additions":additions,"height_updates":{},
            "datasets":dict(datasets),"stats":stats}


def fetch_layer(xml,bounds):
    # Expose one helpful, non-technical failure, not a successful OSM-only download.
    import duckdb
    from shapely.errors import ShapelyError

    try:
        release,rows = source_rows(bounds)
        return build_layer(xml,bounds,release,rows)
    except (OSError,ValueError,KeyError,TypeError,duckdb.Error,ShapelyError) as exc:
        raise ValueError("Overture 建筑补充未下载成功。请检查网络、稍后重试或缩小范围。已有地图不会被覆盖。") from exc


def sidecar(map_file):
    return map_file.with_name(map_file.name.removesuffix(".osm.gz")+".overture-buildings.json.gz")


def is_valid_layer(data,bounds):
    stats=data.get("stats") if isinstance(data,dict) else None
    return (isinstance(stats,dict) and data.get("version")==1
            and data.get("bbox")==list(bounds) and isinstance(data.get("release"),str)
            and bool(RELEASE.fullmatch(data["release"])) and isinstance(data.get("additions"),list)
            and isinstance(data.get("height_updates"),dict)
            and stats.get("new_footprints")==len(data["additions"])<=MAX_ROWS
            and all(type(stats.get(k)) is int and 0<=stats[k]<=MAX_ROWS for k in
                    ("candidate_footprints","new_footprints","with_height_or_floors")))


def cached_status(path,bounds):
    try:
        if not path.is_file() or path.stat().st_size>MAX_PACKED:
            return None
        with gzip.open(path,"rb") as f:
            raw=f.read(MAX_LAYER_JSON+1)
        if len(raw)>MAX_LAYER_JSON:
            return None
        data=json.loads(raw)
        if is_valid_layer(data,bounds):
            return summary(data,path.stat().st_size)
    except (OSError,ValueError,EOFError):
        pass
    return None


def pack_layer(data,bounds):
    if not is_valid_layer(data,bounds):
        raise ValueError("Overture 建筑数据不完整。已有地图不会被覆盖。")
    raw=json.dumps(data,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
    if len(raw)>MAX_LAYER_JSON:
        raise ValueError("Overture 建筑包过大，请缩小范围。")
    packed=gzip.compress(raw,compresslevel=5,mtime=0)
    if len(packed)>MAX_PACKED:
        raise ValueError("Overture 建筑包过大，请缩小范围。")
    return packed


def summary(data,size):
    return {"overture_release":data["release"],"overture_buildings":data["stats"]["new_footprints"],
            "overture_with_height_or_floors":data["stats"]["with_height_or_floors"],"overture_bytes":size}
