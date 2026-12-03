"""Zero-key diary mode: OSM names, local pedestrian routing, standard Godot replay."""

import gzip
from pathlib import Path
import urllib.request
import xml.etree.ElementTree as ET

from .base import BaseMode
from ..clients.osm import OSM_API_URL, parse_osm_api_xml, parse_overpass
from ..core.gridifier import osm_to_grid
from ..core.schema import Stop, Waypoint
from ..core.tiling import slice_around_path
from ..zero_key import plan_diary
from ..city_pack import read_city_pack

WEST_LAKE_BBOX = (120.1370, 30.2255, 120.1760, 30.2600)
MAX_XML_BYTES = 32 * 1024 * 1024


class ZeroKeyError(ValueError):
    """User-actionable input, OSM coverage or connectivity error."""


def _download_bbox(city, bbox):
    if not bbox and city in {"杭州", "杭州市", "Hangzhou", "hangzhou"}:
        return WEST_LAKE_BBOX
    if not bbox:
        raise ValueError(
            "首次联网请用 --city 杭州（西湖预设）或提供 --osm-bbox 西,南,东,北"
        )
    try:
        west, south, east, north = (float(x) for x in bbox.split(","))
    except ValueError as exc:
        raise ValueError("--osm-bbox 格式：西经度,南纬度,东经度,北纬度") from exc
    if not (
        -180 <= west < east <= 180
        and -90 <= south < north <= 90
        and east - west <= 0.08
        and north - south <= 0.08
    ):
        raise ValueError("地图经纬度范围无效或超过 0.08°；请缩小区域")
    return west, south, east, north


def _read_osm(osm_file=None, city="", bbox=None):
    if osm_file:
        cache = Path(osm_file)
        opener = gzip.open if cache.suffix == ".gz" else open
        with opener(cache, "rb") as stream:
            data = stream.read(MAX_XML_BYTES + 1)
    else:
        west, south, east, north = _download_bbox(city, bbox)
        coords = f"{west},{south},{east},{north}"
        req = urllib.request.Request(
            f"{OSM_API_URL}?bbox={coords}",
            headers={
                "User-Agent": "LifeLogRPG/0-key (https://github.com/X3no-07/LifeLogRPG)"
            },
        )
        with urllib.request.urlopen(req, timeout=35) as stream:
            data = stream.read(MAX_XML_BYTES + 1)
    if len(data) > MAX_XML_BYTES:
        raise ValueError("OSM 文件超过 32 MiB；请使用较小的区域")
    return data.decode("utf-8-sig")


class ZeroKeyTextMode(BaseMode):
    def __init__(self, name, diary, config, *, city="", osm_file=None, bbox=None, city_pack=None, matched=None):
        super().__init__(name, config)
        self.diary, self.city, self.osm_file, self.bbox = diary, city, osm_file, bbox
        self.city_pack = city_pack
        self.matched = matched

    def run(self):
        try:
            if self.city_pack:
                root, matched = read_city_pack(self.city_pack, self.diary, self.matched)
                plan = plan_diary(self.diary, root, matched=matched)
                xml = ET.tostring(root, encoding="unicode")
            else:
                xml = _read_osm(self.osm_file, self.city, self.bbox)
                plan = plan_diary(self.diary, xml, matched=self.matched)
            parsed = parse_overpass(parse_osm_api_xml(xml))
        except (OSError, ValueError, ET.ParseError) as exc:
            raise ZeroKeyError(str(exc)) from exc

        self.diary_plan = plan
        p = self.payload
        p.meta.title = " → ".join(s["name"] for s in plan["stops"])
        p.meta.raw_text = self.diary
        waypoints = plan["waypoints"]
        area = slice_around_path([(w["lon"], w["lat"]) for w in waypoints])
        south, west, north, east = area["bbox"]
        height_m, width_m = area["size_m"]
        longest = max(p.map.width, p.map.height)
        p.map.width = max(1, round(longest * width_m / max(height_m, width_m)))
        p.map.height = max(1, round(longest * height_m / max(height_m, width_m)))
        size = (p.map.width, p.map.height)
        p.map.grid, p.map.building_heights, _ = osm_to_grid(parsed, area["bbox"], size)
        projected = {}
        for w in waypoints:
            # Keep fractional cells so each OSM edge replays without snapping across roads.
            x = (w["lon"] - west) / (east - west) * size[0] - 0.5
            y = (north - w["lat"]) / (north - south) * size[1] - 0.5
            t = w["m"] / 1.25
            projected[(w["osm_node"], w["m"])] = (x, y, t)
            p.path.append(Waypoint(x=x, y=y, t=t))
        for stop in plan["stops"]:
            x, y, t = projected[stop["route_node"], stop["arrival_m"]]
            p.stops.append(
                Stop(x=x, y=y, t=t, name=stop["name"], category=stop["category"])
            )
        self._render_ctx = dict(
            bbox=area["bbox"],
            osm=parsed,
            start_name=p.stops[0].name,
            end_name=p.stops[-1].name,
        )
        print(f"[0-key] {p.meta.title} | {plan['total_m']} m | {len(p.path)} OSM 路点")
        return p
