"""User-initiated, bounded Overpass downloads for offline playback."""
import gzip
import hashlib
import json
import math
import os
import re
import stat
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

APIS = ("https://overpass-api.de/api/interpreter",
        "https://overpass.private.coffee/api/interpreter")
RETRY_HTTP = {408, 429, 500, 502, 503, 504}
AGENT = "LifeLogRPG/regions-0.1 (https://github.com/X3no-07/LifeLogRPG)"
MAX_XML = 32 * 1024 * 1024
MAX_PACKS = 96
LABEL = re.compile(r"^[\w\u3400-\u9fff ()（）·-]{2,22}$")


def cache_path(request):
    val=request.get("region_cache")
    if not isinstance(val,str) or not Path(val).is_absolute():
        raise ValueError("找不到本机地区地图缓存。")
    return Path(val)


def bbox_at(lon,lat,radius):
    if any(type(x) not in (float,int) or not math.isfinite(x) for x in (lon,lat,radius)):
        raise ValueError("请输入有效的 WGS84 经度和纬度。")
    if not 73<=lon<=135.1 or not 17.5<=lat<=54 or not .6<=radius<=2:
        raise ValueError("请输入中国范围的 WGS84 坐标，下载半径为 0.6–2 公里。")
    dy=radius/111.195
    dx=dy/math.cos(math.radians(lat))
    return tuple(round(v,5) for v in (lon-dx,lat-dy,lon+dx,lat+dy))


def build_query(bounds):
    west,south,east,north=bounds
    b=f"({south},{west},{north},{east})"
    named='[~"^name(:zh(-Hans)?)?$"~"."]'
    return f'''[out:xml][timeout:35][maxsize:67108864];
(
way["highway"]{b};
way["building"]{b};
way["building:part"]{b};
way["natural"]{b};
way["waterway"]{b};
way["man_made"="pier"]{b};
way["landuse"]{b};
way["leisure"]{b};
way["railway"]{b};
way["amenity"]{b};
way["shop"]{b};
way["tourism"]{b};
nwr["place"~"^(island|islet|archipelago)$"]{named}{b};
nwr["natural"~"^(peak|hill|ridge|arete|volcano|mountain_range|saddle|water|bay|beach|cape|peninsula)$"]{named}{b};
nwr["leisure"~"^(park|garden|nature_reserve)$"]{named}{b};
nwr["boundary"="national_park"]{named}{b};
relation["type"="multipolygon"]["natural"="water"]{b};
relation["type"="multipolygon"]["landuse"]{b};
relation["type"="multipolygon"]["building"]{b};
)->.geometry;
(.geometry;.geometry >>;)->.full;
(
.full;
node["name"]{b};
node["entrance"]{b};
node["barrier"]{b};
node["natural"="tree"]{b};
node["highway"="bus_stop"]{b};
node["railway"]{b};
node["public_transport"]{b};
relation["type"="restriction"]{b};
relation["type"="route"]["route"~"^(bus|subway|train)$"]{b};
);
out body qt;
'''


def fetch_osm(bounds, progress=None):
    query = urllib.parse.urlencode({"data": build_query(bounds)})
    failures = []
    for index, endpoint in enumerate(APIS):
        if index and progress:
            progress("download_backup")
        req = urllib.request.Request(endpoint + "?" + query,
                                     headers={"User-Agent": AGENT, "Accept": "application/xml"})
        try:
            with urllib.request.urlopen(req, timeout=44) as response:
                raw = response.read(MAX_XML + 1)
        except urllib.error.HTTPError as exc:
            if exc.code not in RETRY_HTTP:
                raise ValueError(f"地图下载失败（HTTP {exc.code}）。已有地图仍可用。") from None
            failures.append(f"HTTP {exc.code}")
        except OSError:
            failures.append("连接失败或超时")
        else:
            if len(raw) > MAX_XML:
                raise ValueError("此处地图数据太密，请缩小半径再下载。")
            # An Overpass instance can report a timeout inside a 200 XML response.
            if not raw or b"<remark>" in raw or b"<osm" not in raw[:4096]:
                failures.append("结果不完整")
                continue
            return raw
    raise ValueError("两个地图源都没下载成功（" + " / ".join(failures) +
                     "）。请检查网络、稍后重试，或使用已下载地图。")


def fetch_direct_osm(bounds):
    # One explicitly requested, small neighbourhood, not a tile or bulk service.
    query=urllib.parse.urlencode({"bbox":",".join(map(str,bounds))})
    req=urllib.request.Request("https://api.openstreetmap.org/api/0.6/map?"+query,
                              headers={"User-Agent":AGENT,"Accept":"application/xml"})
    with urllib.request.urlopen(req,timeout=20) as response:
        raw=response.read(MAX_XML+1)
    validate_snapshot(raw,bounds)
    return raw


def validate_snapshot(raw,bounds):
    if not isinstance(raw,bytes) or not raw or len(raw)>MAX_XML:
        raise ValueError("未得到可使用的区域地图。")
    try:
        if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
            raise ValueError("区域地图格式无效。")
        root=ET.fromstring(raw)
    except ET.ParseError:
        raise ValueError("地图服务未返回有效地图。") from None
    if root.tag!="osm" or root.find("remark") is not None:
        raise ValueError("地图服务返回了不完整结果，请缩小半径再试。")
    count=Counter()
    for obj in root:
        t={v.get("k"):v.get("v","") for v in obj.findall("tag")}
        if "name" in t or any(k.startswith("name:zh") for k in t):count["names"]+=1
        if obj.tag=="way" and "highway" in t and len(obj.findall("nd"))>1:count["roads"]+=1
        if "building" in t or "building:part" in t:
            count["buildings"]+=1
            count["heights"]+=int(bool(t.get("height") or t.get("building:levels")))
        if "waterway" in t or t.get("natural")=="water":count["water"]+=1
        if t.get("natural") in ("coastline","bay") or t.get("place")=="sea":count["coast"]+=1
        if "leisure" in t or "landuse" in t or t.get("natural") in ("tree","wood","scrub","grassland","wetland"):count["green"]+=1
        if t.get("route") in ("bus","subway","train"):count["transit"]+=1
        for key in ("user","uid","timestamp","changeset"):
            obj.attrib.pop(key,None)
    if not count["roads"]:raise ValueError("此区域没有找到可用道路，请换个中心点。")
    for el in root.findall("bounds"):root.remove(el)
    root.insert(0,ET.Element("bounds",dict(zip(("minlon","minlat","maxlon","maxlat"),map(str,bounds)))))
    return ET.tostring(root,encoding="utf-8",xml_declaration=True),dict(count)


def _atomic(path,raw):
    part=path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        part.write_bytes(raw)
        os.replace(part,path)
    finally:
        part.unlink(missing_ok=True)


def _catalog(root):
    f=root/"regions.json"
    if not f.is_file():return []
    if f.stat().st_size>65536:raise ValueError("本机地图目录过大。")
    return _decode_catalog(f.read_bytes())["regions"]


def _decode_catalog(raw):
    if len(raw)>65536:raise ValueError("本机地图目录过大。")
    obj=json.loads(raw.decode("utf-8-sig"))
    regions=obj.get("regions") if isinstance(obj,dict) else None
    if not isinstance(regions,list) or any(not isinstance(a,dict) for a in regions):
        raise ValueError("本机地图目录无效。")
    return obj


def _terrain_status(map_file, bounds, progress, fetch):
    path=map_file.with_name(map_file.name.removesuffix(".osm.gz")+".scene-surfaces.json.gz")
    if path.is_file():
        return {"landcover":"worldcover","landcover_bytes":path.stat().st_size}
    if fetch is None:
        return {"landcover":"osm","landcover_bytes":0}
    progress("download_landcover")
    try:
        art=fetch(bounds)
        if (not isinstance(art,dict) or art.get("version")!=1 or art.get("profile")!="regional-art"
                or not isinstance(art.get("surfaces"),list) or len(art["surfaces"])>6000):
            raise ValueError("卫星地表格式异常。")
        encoded=json.dumps(art,separators=(",",":"),allow_nan=False).encode()
        if len(encoded)>5_000_000:raise ValueError("卫星地表包过大。")
        packed=gzip.compress(encoded,compresslevel=5,mtime=0)
        _atomic(path,packed)
        return {"landcover":"worldcover","landcover_bytes":len(packed)}
    except (OSError,ValueError,TypeError,KeyError):
        return {"landcover":"osm","landcover_bytes":0}


def _overture_status(map_file, xml, bounds, progress, fetch):
    from .overture_region import cached_status, fetch_layer, pack_layer, sidecar, summary
    path=sidecar(map_file)
    cached=cached_status(path,bounds)
    if cached is not None:
        return cached
    progress("download_overture")
    try:
        data=(fetch or fetch_layer)(xml,bounds)
        packed=pack_layer(data,bounds)
        _atomic(path,packed)
    except (OSError,ImportError) as exc:
        raise ValueError("Overture 建筑补充未能保存或缺少下载组件。已有地图不会被覆盖。") from exc
    return summary(data,len(packed))


def install(request,progress,fetch=None,terrain_fetch=None,water_fetch=None,overture_fetch=None,ocean_fetch=None,elevation_fetch=None):
    name=request.get("area_name","")
    if not isinstance(name,str) or not LABEL.fullmatch(name.strip()):
        raise ValueError("请给地图取一个 2–22 字的本地名称。")
    name=name.strip()
    if name in {"上海","杭州","济宁","西安"}:
        raise ValueError("请使用片区名，不要仅用保留的城市名。")
    bounds=bbox_at(request.get("lon"),request.get("lat"),request.get("radius"))
    root=cache_path(request)
    ident="pack-"+hashlib.sha256(json.dumps(bounds).encode()).hexdigest()[:14]
    filename=root/"regions"/(ident+".osm.gz")
    regions=_catalog(root)
    from .water_repair import complete_water, fetch_relation
    def ocean_status(path, release, stats):
        # Test callers supplying a snapshot never touch the network by default.
        if fetch is not None and ocean_fetch is None:
            return {}
        if not stats.get("coast") and ocean_fetch is None:
            return {}
        from .overture_ocean import install as install_ocean
        if ocean_fetch is None:
            return install_ocean(path,bounds,release,progress)
        return install_ocean(path,bounds,release,progress,fetch=ocean_fetch)
    def elevation_status(path):
        if elevation_fetch is None and any(f is not None for f in (fetch,overture_fetch,ocean_fetch)):
            return {}
        from .elevation import install as install_elevation
        return install_elevation(path,bounds,progress,fetch=elevation_fetch)
    if water_fetch is None and fetch is None:
        water_fetch=fetch_relation
    if terrain_fetch is None and fetch is None:
        from .worldcover import fetch_landcover
        terrain_fetch=fetch_landcover
    for entry in regions:
        if entry.get("city")==name and entry.get("id")!=ident:
            raise ValueError("此名称已保存了另一片区域，请另取名。")
        if entry.get("id")==ident and filename.is_file():
            with gzip.open(filename,"rb") as f:
                xml=f.read(MAX_XML+1)
            xml,stats=validate_snapshot(xml,bounds)
            overture=_overture_status(filename,xml,bounds,progress,overture_fetch)
            overture.update(ocean_status(filename,overture["overture_release"],stats))
            if any(entry.get(k)!=v for k,v in overture.items()):
                entry.update(overture)
                _atomic(root/"regions.json",json.dumps({"regions":regions},ensure_ascii=False,separators=(",",":")).encode())
            water_count=0
            if water_fetch is not None:
                try:
                    water_count=complete_water(filename,xml,progress,water_fetch)
                except (OSError,ValueError,ET.ParseError,EOFError):
                    pass
            terrain=_terrain_status(filename,bounds,progress,terrain_fetch)
            terrain.update(elevation_status(filename))
            return {"entry":entry,"cached":True,"water_areas_repaired":water_count,**terrain,**overture}
    if len(regions)>=MAX_PACKS:raise ValueError("最多保存 96 个地区地图。")
    root.mkdir(parents=True,exist_ok=True)
    filename.parent.mkdir(parents=True,exist_ok=True)
    progress("download")
    source="OpenStreetMap / Overpass"
    if fetch is not None:
        raw=fetch(bounds)
    elif request.get("prefer_direct_osm") is True and request["radius"]<=1.5:
        try:
            raw=fetch_direct_osm(bounds)
            source="OpenStreetMap API / ODbL"
        except (OSError,ValueError):
            progress("download_backup")
            raw=fetch_osm(bounds,progress)
    else:
        raw=fetch_osm(bounds,progress)
    progress("validate_download")
    xml,stats=validate_snapshot(raw,bounds)
    packed=gzip.compress(xml,compresslevel=5,mtime=0)
    overture=_overture_status(filename,xml,bounds,progress,overture_fetch)
    overture.update(ocean_status(filename,overture["overture_release"],stats))
    progress("save_region")
    _atomic(filename,packed)
    entry={"city":name,"title":name+" · 已下载","id":ident,"bbox":list(bounds),"bytes":len(packed),
           "source":source,"stats":stats,"downloaded_at":int(time.time()),**overture}
    out=[x for x in regions if x.get("id")!=ident]+[entry]
    _atomic(root/"regions.json",json.dumps({"regions":out},ensure_ascii=False,separators=(",",":")).encode())
    water_count=complete_water(filename,xml,progress,water_fetch)
    terrain=_terrain_status(filename,bounds,progress,terrain_fetch)
    terrain.update(elevation_status(filename))
    return {"entry":entry,"cached":False,"water_areas_repaired":water_count,**terrain,**overture}


# No globs or user-controlled paths. These are the only per-download artifacts
# produced by install() and place_search.save_focus(); presets and bakes never
# participate in this operation.
_PACK_SUFFIXES = (
    ".osm.gz", ".scene-surfaces.json.gz", ".overture-buildings.json.gz",
    ".overture-ocean.json.gz", ".water-areas.json.gz", ".elevation.json.gz",
    ".focus.json",
)
_PRESET_NAMES = frozenset(("上海", "杭州", "济宁", "西安"))


def _archive_link(path):
    junction = getattr(path, "is_junction", None)
    return path.is_symlink() or (junction is not None and junction())


def _archive_regular(path):
    try:
        return stat.S_ISREG(path.lstat().st_mode) and not _archive_link(path)
    except FileNotFoundError:
        return False


def remove_pack(request):
    """Unregister precisely one downloaded region and archive its local files."""
    root = cache_path(request)
    area = request.get("area")
    if not isinstance(area, str) or not LABEL.fullmatch(area) or area in _PRESET_NAMES:
        raise ValueError("请选择一张已下载的地区地图。预置地图不能移除。")
    registry, region_dir, trash = root/"regions.json", root/"regions", root/".trash"
    if (root.name != "map-packs" or any(_archive_link(d) for d in (root,registry,region_dir,trash))
            or not root.is_dir() or not region_dir.is_dir() or not _archive_regular(registry)):
        raise ValueError("本机地图目录不可用，没有移除任何地图。")
    if registry.stat().st_size>65536:
        raise ValueError("本机地图目录过大。")
    original = registry.read_bytes()
    doc = _decode_catalog(original)
    regions = doc["regions"]
    chosen = [entry for entry in regions if entry.get("city") == area]
    if len(chosen) != 1:
        raise ValueError("这张地图已不在下载列表中，请刷新后重选。")
    entry = chosen[0]
    ident = entry.get("id")
    if (not isinstance(ident, str) or not re.fullmatch(r"pack-[a-f0-9]{14}", ident)
            or request.get("pack_id", ident) != ident
            or sum(other.get("id") == ident for other in regions) != 1):
        raise ValueError("该地图的登记已变化或不完整，请刷新后重选。")

    sources = []
    for suffix in _PACK_SUFFIXES:
        path = region_dir/(ident+suffix)
        if not _archive_regular(path):
            if suffix == ".osm.gz" or path.exists() or _archive_link(path):
                raise ValueError("该地图缺少有效的本机文件，没有移除任何地图。")
            continue
        sources.append(path)

    archive = None
    moved = []
    try:
        trash.mkdir(exist_ok=True)
        if not trash.is_dir() or _archive_link(trash):
            raise OSError("Invalid trash path")
        archive = Path(tempfile.mkdtemp(prefix=ident+"-", dir=trash))
        # Keep the catalog entry beside the archived map and sidecars for manual recovery.
        (archive/"entry.json").write_text(json.dumps(entry,ensure_ascii=False),encoding="utf-8")
        for src in sources:
            dest = archive/src.name
            src.rename(dest)
            moved.append((src,dest))
        if registry.read_bytes() != original:
            raise OSError("Catalog changed")
        remaining = [other for other in regions if other is not entry]
        _atomic(registry,json.dumps({**doc,"regions":remaining},ensure_ascii=False,
                                    separators=(",", ":")).encode())
    except (OSError, ValueError) as exc:
        incomplete = False
        for src,dest in reversed(moved):
            try:
                if src.exists() or _archive_link(src):
                    incomplete = True
                else:
                    dest.rename(src)
            except OSError:
                incomplete = True
        if archive is not None and not incomplete:
            try:
                (archive/"entry.json").unlink(missing_ok=True)
                archive.rmdir()
            except OSError:
                pass
        if incomplete:
            raise ValueError("地图未能完整移除；原文件仍保存在本机地图归档中。") from exc
        raise ValueError("地图移除失败，原文件未删除，请稍后重试。") from exc
    return {"deleted_area": area}
