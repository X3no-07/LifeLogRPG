"""Install the public OUC Laoshan walking example into a build's data directory."""
import argparse
import gzip
import json
import sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from baker.download_regions import MAX_XML, _atomic, _catalog, _terrain_status, validate_snapshot
from baker.route_review import open_index
from baker.worldcover import fetch_landcover
from baker.zero_key import plan_diary

IDENT = "ouc-laoshan"
CITY = "海大崂山校区"
EXAMPLE = "从第二食堂步行到中国海洋大学崂山校区图书馆。"
STOPS = ("第二食堂", "中国海洋大学崂山校区图书馆")
MAP_BOUNDS = (120.4795, 36.1488, 120.515, 36.1777)
CAMPUS_BOUNDS = (120.4906, 36.1546, 120.504, 36.171)


def download_osm():
    params = urlencode({"bbox": ",".join(map(str, MAP_BOUNDS))})
    request = Request("https://api.openstreetmap.org/api/0.6/map?" + params,
                      headers={"User-Agent": "LifeLogRPG regional example (+https://github.com/X3no-07/LifeLogRPG)"})
    with urlopen(request, timeout=30) as response:
        return response.read(MAX_XML + 1)


def prepare(data, raw, satellite=True):
    catalog = _catalog(data)
    xml, stats = validate_snapshot(raw, MAP_BOUNDS)
    packed = gzip.compress(xml, compresslevel=5, mtime=0)
    target = data / "regions" / (IDENT + ".osm.gz")
    if any(e.get("city") == CITY and e.get("id") != IDENT for e in catalog):
        raise ValueError("已有同名地区，请先检查地区目录。")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Validate both public stops and a genuine walking route before installing.
    trial = target.with_name(".ouc-laoshan-check.osm.gz")
    try:
        _atomic(trial, packed)
        with open_index(trial) as index:
            preview = index.preview(EXAMPLE)
            if tuple(s["name"] for s in preview["stops"]) != STOPS:
                raise ValueError("地图缺少示例地名。")
            plan = plan_diary(EXAMPLE, xml.decode("utf-8"), matched=index.select(preview["stops"]))
        if len(plan["waypoints"]) < 3 or not 0 < plan["total_m"] < 1800:
            raise ValueError("未找到合理的校内步行路线。")
    finally:
        trial.unlink(missing_ok=True)
    _atomic(target, packed)
    terrain = _terrain_status(target, CAMPUS_BOUNDS, print, fetch_landcover if satellite else None)
    entry = {"city": CITY, "id": IDENT, "title": CITY + " · 校内示例",
             "bbox": list(MAP_BOUNDS), "example": EXAMPLE, "renderer": "tinyworlds",
             "source": "OpenStreetMap contributors / ODbL", "bytes": len(packed), "stats": stats}
    out = {"regions": [e for e in catalog if e.get("id") != IDENT] + [entry]}
    _atomic(data / "regions.json", json.dumps(out, ensure_ascii=False).encode("utf-8"))
    return {"route_m": plan["total_m"], "route_nodes": len(plan["waypoints"]), **terrain}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path, help="开发 data 或 Windows 随包 runtime/data")
    parser.add_argument("--osm", type=Path, help="用已有的崂山区域 OSM XML，不请求 OSM")
    parser.add_argument("--no-satellite", action="store_true", help="不请求 ESA WorldCover")
    args = parser.parse_args()
    try:
        raw = download_osm() if args.osm is None else args.osm.read_bytes()
        print(json.dumps(prepare(args.data, raw, not args.no_satellite), ensure_ascii=False))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"崂山示例未能准备：{exc}\n")


if __name__ == "__main__":
    main()
