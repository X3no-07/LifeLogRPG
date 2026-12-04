"""Cache clipped, source-backed ocean surfaces for both offline renderers."""
import gzip
import json
import math
import tempfile
from pathlib import Path

from .overture_region import (
    CATALOG, MAX_FILES, MAX_INDEX, RELEASE, _connection, _get, _polygons,
    _validated_urls,
)

MAX_ROWS = 512
MAX_WKB = 2_000_000
MAX_JSON = 2_000_000
MAX_POINTS = 40_000


def sidecar(map_file):
    path = Path(map_file)
    return path.with_name(path.name.removesuffix(".osm.gz")+".overture-ocean.json.gz")


def source_shapes(bounds, release):
    if not isinstance(release, str) or not RELEASE.fullmatch(release):
        raise ValueError("海面数据的发行版本无效。")
    index = _get(f"{CATALOG}/{release}/collections.parquet", MAX_INDEX)
    w, s, e, n = bounds
    where = "bbox.xmin <= ? AND bbox.xmax >= ? AND bbox.ymin <= ? AND bbox.ymax >= ?"
    with tempfile.TemporaryDirectory(prefix="lifelog-ocean-") as tmp, _connection() as conn:
        path = Path(tmp)/"items.parquet"
        path.write_bytes(index)
        if not conn.execute("SELECT 1 FROM read_parquet(?) WHERE collection='water' LIMIT 1",
                            [str(path)]).fetchone():
            raise ValueError("当前目录不包含水域图层。")
        rows = conn.execute(
            f"SELECT assets.aws.href FROM read_parquet(?) WHERE collection='water' AND {where} LIMIT ?",
            [str(path),e,w,n,s,MAX_FILES+1]).fetchall()
        urls = _validated_urls(rows, release, water=True)
        if not urls:
            return []
        rows = conn.execute(
            "SELECT CASE WHEN octet_length(geometry) <= ? THEN geometry ELSE NULL END "
            f"FROM read_parquet(?) WHERE subtype='ocean' AND {where} LIMIT ?",
            [MAX_WKB,urls,e,w,n,s,MAX_ROWS+1]).fetchall()
    if len(rows)>MAX_ROWS or any(v is None for v, in rows):
        raise ValueError("海面边界太复杂，请缩小下载范围。")
    return [v for v, in rows]


def clip_shapes(shapes, bounds):
    from shapely import from_wkb, make_valid, union_all
    from shapely.geometry import box, shape

    bbox = box(*bounds)
    clipped = []
    for idx, raw in enumerate(shapes):
        if idx >= MAX_ROWS:
            raise ValueError("海面数据过多。")
        geometry = from_wkb(raw) if isinstance(raw, bytes) else shape(raw)
        clipped.extend(_polygons(make_valid(geometry).intersection(bbox)))
    # Dissolve tile seams, but keep the actual holes for islands and the mainland.
    joined = union_all(clipped).simplify(.000002, preserve_topology=True)
    points = 0
    areas = []
    for part in _polygons(joined.normalize()):
        if part.is_empty or part.area < 1e-10:
            continue
        rings = [[[round(x,7),round(y,7)] for x,y in r.coords]
                 for r in [part.exterior,*part.interiors]]
        points += sum(map(len,rings))
        if points > MAX_POINTS or len(areas) >= MAX_ROWS:
            raise ValueError("海面边界太复杂，请缩小下载范围。")
        areas.append({"type":"ocean","nodes":rings[0],"holes":rings[1:]})
    return areas


def load(map_file, bounds=None, release=None):
    try:
        with gzip.open(sidecar(map_file),"rb") as f:
            raw=f.read(MAX_JSON+1)
        if len(raw)>MAX_JSON:
            return None
        p=json.loads(raw)
        actual=p["bbox"]
        if (p["version"]!=1 or not RELEASE.fullmatch(p["release"])
                or not isinstance(actual,list) or len(actual)!=4
                or not all(type(v) in (int,float) and math.isfinite(v) for v in actual)
                or not (-180<=actual[0]<actual[2]<=180 and -90<=actual[1]<actual[3]<=90)
                or bounds is not None and actual!=list(bounds)
                or release is not None and p["release"]!=release
                or not isinstance(p["areas"],list) or len(p["areas"])>MAX_ROWS):
            return None
        w,s,e,n=actual
        points=0
        for row in p["areas"]:
            if row["type"]!="ocean" or not isinstance(row["holes"],list):
                return None
            for ring in [row["nodes"],*row["holes"]]:
                if not isinstance(ring,list) or len(ring)<4 or ring[0]!=ring[-1]:
                    return None
                points+=len(ring)
                if points>MAX_POINTS:
                    return None
                for xy in ring:
                    if (not isinstance(xy,list) or len(xy)!=2
                            or not all(type(v) in (float,int) and math.isfinite(v) for v in xy)
                            or not (w-1e-7<=xy[0]<=e+1e-7 and s-1e-7<=xy[1]<=n+1e-7)):
                        return None
        return p
    except (OSError,EOFError,ValueError,KeyError,TypeError):
        return None


def install(map_file, bounds, release, progress, fetch=source_shapes):
    from .download_regions import _atomic
    import duckdb
    from shapely.errors import ShapelyError

    if (cached:=load(map_file,bounds,release)) is not None:
        return {"ocean_status":"ready","ocean_areas":len(cached["areas"])}
    progress("download_ocean")
    try:
        try:
            shapes=fetch(bounds,release)
        except duckdb.HTTPException as exc:
            if not any(str(code) in str(exc) for code in (429,502,503,504)):
                raise
            shapes=fetch(bounds,release)
        areas=clip_shapes(shapes,bounds)
        obj={"version":1,"release":release,"bbox":list(bounds),"areas":areas}
        raw=json.dumps(obj,separators=(",",":"),allow_nan=False).encode()
        if len(raw)>MAX_JSON:
            raise ValueError("海面数据包过大。")
        _atomic(sidecar(map_file),gzip.compress(raw,compresslevel=5,mtime=0))
        return {"ocean_status":"ready","ocean_areas":len(areas)}
    except (OSError,ValueError,KeyError,TypeError,duckdb.Error,ShapelyError):
        # Keep any older valid sea layer and any usable map, and allow a retry.
        return {"ocean_status":"unavailable","ocean_areas":len((load(map_file,bounds) or {}).get("areas",[]))}
