"""Optional prepared art for a bundled demo; never affects the route graph."""
import gzip
import hashlib
import json
from pathlib import Path

from PIL import Image
from .westlake_art import Frame, WIDTH, HEIGHT, _map_point

CLASSES = frozenset({"forest","meadow","scrub","lawn","lake","wetland","housing","campus",
                     "shopfront","court","court_green","athletics","athletics_infield","pitch","plaza",
                     "construction","industrial"})


def _sidecar(entry, suffix):
    source = Path(entry["map_path"])
    return source.with_name(source.name.removesuffix(".osm.gz") + suffix)


def load_surface(entry):
    path = _sidecar(entry, ".scene-surfaces.json.gz")
    if not path.is_file():
        return []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        raw = f.read(5_000_001)
    if len(raw) > 5_000_000:
        raise ValueError("地区美术图层过大。")
    doc = json.loads(raw)
    if doc.get("profile") not in ("jining-showcase","regional-art") or doc.get("version") != 1:
        return []
    polygons = doc.get("surfaces")
    if not isinstance(polygons, list) or len(polygons) > 6000:
        raise ValueError("地区美术图层格式无效。")
    return [p for p in polygons if isinstance(p,dict) and isinstance(p.get("kind"),str) and p["kind"] in CLASSES]


def has_satellite_layer(entry):
    path=_sidecar(entry,".scene-surfaces.json.gz")
    return path.is_file()


def route_key(route):
    return hashlib.sha256(json.dumps([[round(x,7),round(y,7)] for x,y in route],
                                     separators=(",",":")).encode()).hexdigest()


def prepared_frame(route, entry):
    folder = _sidecar(entry, ".showcase")
    meta = folder / "atlas.json"
    if not meta.is_file():
        return None
    try:
        doc = json.loads(meta.read_text(encoding="utf-8"))
        if doc.get("route_key") != route_key(route):
            return None
        geo,rect=doc["geo"],doc["rect"]
        def project(pos):
            x,y=_map_point(*pos,geo)
            return x-rect["x0"],y-rect["y0"]
        with Image.open(folder/"ground.png") as base, Image.open(folder/"front.png") as front:
            if base.size != (WIDTH, HEIGHT) or front.size != base.size:
                return None
            return Frame(base.convert("RGBA"),front.convert("RGBA"),project,geo["kz"])
    except (ValueError, OSError, TypeError, KeyError):
        return None
