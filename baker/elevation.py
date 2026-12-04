"""Small, offline terrain grid derived from public Mapzen/AWS Terrarium tiles."""
import gzip
import io
import json
import math
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

SOURCE = "Mapzen / AWS Terrain Tiles"
ATTRIBUTION = "https://registry.opendata.aws/terrain-tiles/"
ZOOM = 12
TILE = 256
MAX_TILE = 350_000
MAX_GRID = 161
MAX_JSON = 320_000


def sidecar(map_file):
    p = Path(map_file)
    return p.with_name(p.name.removesuffix(".osm.gz") + ".elevation.json.gz")


def _mercator(lon, lat):
    world = TILE * 2 ** ZOOM
    return ((lon + 180) / 360 * world - .5,
            (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * world - .5)


def _fetch(x, y):
    from .download_regions import AGENT
    suffix = f"terrarium/{ZOOM}/{x}/{y}.png"
    hosts = ("https://elevation-tiles-prod.s3.amazonaws.com",
             "https://s3.us-east-1.amazonaws.com/elevation-tiles-prod")
    for attempt, host in enumerate(hosts):
        req = urllib.request.Request(f"{host}/{suffix}", headers={"User-Agent": AGENT})
        try:
            with urllib.request.urlopen(req, timeout=7) as resp:
                data = resp.read(MAX_TILE + 1)
            break
        except urllib.error.HTTPError as exc:
            if attempt or exc.code not in (408, 429, 500, 502, 503, 504):
                raise
        except OSError:
            if attempt:
                raise
    if len(data) > MAX_TILE:
        raise ValueError("elevation tile too large")
    with Image.open(io.BytesIO(data)) as im:
        if im.format != "PNG" or im.size != (TILE, TILE):
            raise ValueError("invalid elevation tile")
        return im.convert("RGB")


def _blend(a, b, c, d, u, v):
    return (a * (1-u) + b * u) * (1-v) + (c * (1-u) + d * u) * v


def make_grid(bounds, fetch=None):
    fetch = fetch or _fetch
    w, s, e, n = bounds
    if not (73 <= w < e <= 136 and 17 <= s < n <= 55 and e-w <= .07 and n-s <= .05):
        raise ValueError("unsupported terrain coverage")
    x0, y0 = _mercator(w, n)
    x1, y1 = _mercator(e, s)
    keys = [(x,y) for x in range(int(x0)//TILE, (int(x1)+1)//TILE+1)
                  for y in range(int(y0)//TILE, (int(y1)+1)//TILE+1)]
    if len(keys) > 6:
        raise ValueError("too many elevation tiles")
    with ThreadPoolExecutor(max_workers=4) as pool:
        tiles = dict(zip(keys, pool.map(lambda p: fetch(*p), keys)))
    pix = {k:t.load() for k,t in tiles.items()}
    def meter(x, y):
        r,g,b = pix[(x//TILE,y//TILE)][x%TILE,y%TILE]
        return r*256+g+b/256-32768
    cols = min(MAX_GRID, max(2, math.ceil((e-w)*111_195*math.cos(math.radians((s+n)/2))/30)+1))
    rows = min(MAX_GRID, max(2, math.ceil((n-s)*111_195/30)+1))
    heights = []
    for j in range(rows):
        for i in range(cols):
            lon,lat = w + (e-w)*i/(cols-1), n - (n-s)*j/(rows-1)
            x,y = _mercator(lon,lat)
            ix,iy = math.floor(x),math.floor(y)
            heights.append(round(_blend(meter(ix,iy),meter(ix+1,iy),meter(ix,iy+1),meter(ix+1,iy+1),x-ix,y-iy)))
    return {"version":1,"source":SOURCE,"bbox":list(bounds),"cols":cols,"rows":rows,"meters":heights}


def load(map_file, bounds):
    try:
        with gzip.open(sidecar(map_file),"rb") as file:
            data = file.read(MAX_JSON+1)
        if len(data) > MAX_JSON:
            return None
        g = json.loads(data)
        if g.get("version") != 1 or g.get("source") != SOURCE or g.get("bbox") != list(bounds):
            return None
        cols,rows,h = g.get("cols"),g.get("rows"),g.get("meters")
        if (type(cols) is not int or type(rows) is not int or not 2<=cols<=MAX_GRID or
                not 2<=rows<=MAX_GRID or not isinstance(h,list) or len(h)!=cols*rows or
                not all(type(z) is int and -12000<=z<=9000 for z in h)):
            return None
        return g
    except (OSError, EOFError, ValueError, AttributeError):
        return None


def install(map_file, bounds, progress, fetch=None):
    from .download_regions import _atomic
    if load(map_file,bounds) is not None:
        return {"elevation_status":"ready"}
    progress("download_elevation")
    try:
        grid = make_grid(bounds,fetch)
        raw = json.dumps(grid,separators=(",",":")).encode()
        _atomic(sidecar(map_file),gzip.compress(raw,compresslevel=5,mtime=0))
        return {"elevation_status":"ready"}
    except (OSError, ValueError, KeyError, OverflowError):
        return {"elevation_status":"unavailable"}


def sample(grid, lon, lat):
    """Same bilinear sampler as the Tinyworlds adapter (integer-meter inputs)."""
    w,s,e,n = grid["bbox"]
    cols,rows,h = grid["cols"],grid["rows"],grid["meters"]
    u = max(0,min(cols-1,(lon-w)/(e-w)*(cols-1)))
    v = max(0,min(rows-1,(n-lat)/(n-s)*(rows-1)))
    x,y = min(cols-2,int(u)),min(rows-2,int(v))
    i = y*cols+x
    return _blend(h[i],h[i+1],h[i+cols],h[i+cols+1],u-x,v-y)
