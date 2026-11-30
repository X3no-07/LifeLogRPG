"""GBA (Global Building Atlas) 楼轮廓补充

只补 OSM 缺的楼: GBA.ODbLPolygon 的楼轮廓 (HuggingFace zhu-xlab/GBA.ODbLPolygon,
5°x5° GeoJSON 瓦片, 坐标 EPSG:3857 米) 按 bake bbox 裁出来, 去掉跟 OSM 楼
重叠的, 剩下的并进 parsed_osm["buildings"]。OSM 有的楼不动, GBA 只补缺的。

高度: 这个文件没有高度字段, levels 统一 1 (约 3 米/层, 画 1 层);
高度 LoD1 以后等 GBA.Height 核实了再接。

瓦片是本地缓存文件 (不入库, 171MB+): 默认 <仓库>/data/gba/,
也可由环境变量 LIFELOG_GBA_DIR 或 config["gba"]["data_dir"] 指定。
没瓦片 / 读失败就跳过, 只记日志, 绝不影响烘焙主流程。

依赖: 只用标准库 (json/math/os/pathlib)。没装 shapely/geopandas 也能跑。
"""
import json
import math
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# GBA 瓦片是 5° x 5°; 文件名如 e115_n40_e120_n35 (经度 115-120, 纬度 35-40)
TILE_DEG = 5
# Web Mercator (EPSG:3857) 地球半径 (米)
EARTH_R = 6378137.0
# 太小的多边形当噪声丢掉 (平方米, 投影坐标下算)
MIN_AREA_M2 = 4.0
# 去重阈值: GBA 楼的顶点落进某栋 OSM 楼的比例超过这个就当重复
DUP_VERTEX_FRAC = 0.5

Ring = List[Tuple[float, float]]  # [(lng, lat), ...] 闭合环


# ----------------------------------------------------------------------------
#  瓦片名
# ----------------------------------------------------------------------------

def _hem_lon(lon_min: int) -> str:
    # GBA 文件名经度 3 位零垫 (如 e115、w075、e000)
    return f"e{lon_min:03d}" if lon_min >= 0 else f"w{-lon_min:03d}"


def _hem_lat(lat: int) -> str:
    # GBA 文件名纬度 2 位零垫 (如 n40、n05、s05)
    return f"n{lat:02d}" if lat >= 0 else f"s{-lat:02d}"


def tile_name_for_lon_lat(lon: float, lat: float) -> str:
    """一点所在的 5° 瓦片名, 如 (116.6, 35.4) -> e115_n40_e120_n35。"""
    lon_min = math.floor(lon / TILE_DEG) * TILE_DEG
    lat_min = math.floor(lat / TILE_DEG) * TILE_DEG
    return (f"{_hem_lon(lon_min)}_{_hem_lat(lat_min + TILE_DEG)}_"
            f"{_hem_lon(lon_min + TILE_DEG)}_{_hem_lat(lat_min)}")


def tile_names_for_bbox(bbox: Tuple[float, float, float, float]) -> List[str]:
    """bbox (min_lat, min_lng, max_lat, max_lng) 覆盖的瓦片名 (通常 1 个,
    跨 5° 线时 2-4 个)。"""
    min_lat, min_lng, max_lat, max_lng = bbox
    names: List[str] = []
    lon = math.floor(min_lng / TILE_DEG) * TILE_DEG
    while lon <= max_lng:
        lat = math.floor(min_lat / TILE_DEG) * TILE_DEG
        while lat <= max_lat:
            # 用瓦片中心点算名 (边界点 floor 可能飘, 中心点稳)
            names.append(tile_name_for_lon_lat(lon + TILE_DEG / 2, lat + TILE_DEG / 2))
            lat += TILE_DEG
        lon += TILE_DEG
    return sorted(set(names))


# ----------------------------------------------------------------------------
#  坐标转换
# ----------------------------------------------------------------------------

def mercator_to_wgs84(x: float, y: float) -> Tuple[float, float]:
    """EPSG:3857 米 -> (lng, lat) 度。"""
    lng = math.degrees(x / EARTH_R)
    lat = math.degrees(2.0 * math.atan(math.exp(y / EARTH_R)) - math.pi / 2.0)
    return (lng, lat)


def _ring_to_wgs84(ring_m: List[List[float]]) -> Ring:
    """投影环 (米) -> WGS84 环 (度)。首尾闭合保留。"""
    out: Ring = []
    for p in ring_m:
        if len(p) < 2:
            continue
        out.append(mercator_to_wgs84(float(p[0]), float(p[1])))
    return out


def _looks_like_degrees(max_abs_x: float, max_abs_y: float) -> bool:
    """GBA 自述: 有些文件看着像 EPSG:4326, 统一按 EPSG:3857 处理。
    按整块瓦片的量级自检 (不按单个环: 1 米的小楼在原点附近看着像度数):
    坐标绝对值都 <= 180/90 就是度, 否则是米。一块 5° 瓦片在米制下
    跨度约 50 万米, 不可能全落在 ±180 里。"""
    return max_abs_x <= 180.0 and max_abs_y <= 90.0


def _polygon_area(ring: List[List[float]]) -> float:
    """鞋带公式算面积 (绝对值), 单位跟输入一致 (米制下是平方米)。"""
    s = 0.0
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        s += x1 * y2 - x2 * y1
    return abs(s) * 0.5


# 4 平米换算成平方度 (赤道近似, 只当噪声阈值)
DEG2_MIN_AREA = MIN_AREA_M2 / (111319.49 ** 2)


def _ring_bbox(ring: Ring) -> Tuple[float, float, float, float]:
    """(min_lng, min_lat, max_lng, max_lat)。"""
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    return (min(xs), min(ys), max(xs), max(ys))


def _bbox_intersects(a: Tuple[float, float, float, float],
                     b: Tuple[float, float, float, float]) -> bool:
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


# ----------------------------------------------------------------------------
#  纯 Python 多边形工具 (没 shapely 也能跑)
# ----------------------------------------------------------------------------

def _point_in_polygon(x: float, y: float, ring: Ring) -> bool:
    """射线法。点在边上算在内 (先判边上)。"""
    n = len(ring)
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        # 点在边上
        if min(xi, xj) - 1e-12 <= x <= max(xi, xj) + 1e-12 and \
                min(yi, yj) - 1e-12 <= y <= max(yi, yj) + 1e-12:
            cross = (x - xi) * (yj - yi) - (y - yi) * (xj - xi)
            if abs(cross) <= 1e-9 * (abs(xj - xi) + abs(yj - yi) + 1e-12):
                return True
        if (yi > y) != (yj > y):
            xinters = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < xinters:
                inside = not inside
        j = i
    return inside


def _ring_centroid(ring: Ring) -> Tuple[float, float]:
    """顶点平均 (小楼够用, 不用面积加权)。"""
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


def _rings_overlap(gba_ring: Ring, osm_ring: Ring,
                   osm_bbox: Tuple[float, float, float, float]) -> bool:
    """GBA 楼是不是跟某栋 OSM 楼重复 (GBA 里很多楼本来就源自 OSM)。
    判据 (任一成立即重复):
    - GBA 质心落在 OSM 楼内;
    - OSM 楼任一顶点落在 GBA 楼内;
    - GBA 楼过半顶点落在 OSM 楼内。"""
    gb = _ring_bbox(gba_ring)
    if not _bbox_intersects(gb, osm_bbox):
        return False
    cx, cy = _ring_centroid(gba_ring)
    if _point_in_polygon(cx, cy, osm_ring):
        return True
    for (x, y) in osm_ring:
        if _point_in_polygon(x, y, gba_ring):
            return True
    inside = 0
    total = 0
    for (x, y) in gba_ring:
        total += 1
        if _point_in_polygon(x, y, osm_ring):
            inside += 1
    return total > 0 and inside / total > DUP_VERTEX_FRAC


# ----------------------------------------------------------------------------
#  瓦片读取
# ----------------------------------------------------------------------------

def resolve_data_dir(config: Optional[Dict[str, Any]] = None) -> Path:
    """GBA 瓦片目录: 环境变量 > config["gba"]["data_dir"] > <仓库>/data/gba。"""
    env = os.environ.get("LIFELOG_GBA_DIR")
    if env:
        return Path(env)
    if config:
        gba_cfg = config.get("gba") or {}
        if gba_cfg.get("data_dir"):
            return Path(str(gba_cfg["data_dir"]))
    return Path(__file__).resolve().parents[2] / "data" / "gba"


def load_gba_tile(path: Path) -> List[Ring]:
    """读一个 GBA GeoJSON 瓦片, 返回全部楼的外环 (WGS84 度, 闭合)。
    只取 Polygon/MultiPolygon 的外环, 洞忽略 (栅格化本来就按外环填)。
    太小的环 (< 4 平米) 丢掉。坐标系按整块瓦片的量级判定 (米 / 度)。"""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    # 第一遍: 收外环 + 全瓦片坐标量级
    raw_rings: List[List[List[float]]] = []
    max_abs_x = 0.0
    max_abs_y = 0.0
    for feat in data.get("features", []) or []:
        geom = feat.get("geometry") or {}
        gtype = geom.get("type", "")
        coords = geom.get("coordinates") or []
        polys: List[List[List[float]]] = []
        if gtype == "Polygon":
            polys = [coords] if coords else []
        elif gtype == "MultiPolygon":
            polys = [p for p in coords if p]
        else:
            continue
        for poly in polys:
            if not poly:
                continue
            outer = poly[0]
            if len(outer) < 4:  # 至少 3 个不同点 + 闭合点
                continue
            raw_rings.append(outer)
            for p in outer:
                if len(p) >= 2:
                    max_abs_x = max(max_abs_x, abs(float(p[0])))
                    max_abs_y = max(max_abs_y, abs(float(p[1])))
    in_degrees = _looks_like_degrees(max_abs_x, max_abs_y)
    min_area = DEG2_MIN_AREA if in_degrees else MIN_AREA_M2
    # 第二遍: 转坐标 + 过滤噪声
    rings: List[Ring] = []
    for outer in raw_rings:
        if _polygon_area(outer) < min_area:
            continue
        if in_degrees:
            ring = [(float(p[0]), float(p[1])) for p in outer if len(p) >= 2]
        else:
            ring = _ring_to_wgs84(outer)
        if len(ring) >= 4:
            rings.append(ring)
    return rings


def gba_buildings_for_bbox(data_dir: Path,
                           bbox: Tuple[float, float, float, float],
                           pad_deg: float = 0.0) -> Tuple[List[Dict[str, Any]], List[str]]:
    """bbox (min_lat, min_lng, max_lat, max_lng) 内的 GBA 楼, 转成
    parse_overpass 的 building 形状。返回 (buildings, 用到的瓦片名)。
    瓦片文件不存在返回 ([], [缺的瓦片名])。
    注意: 只取跟 bbox 相交的楼 (pad 默认 0)。框外的楼画不到网格上、
    也进不了渲染图, 算进来只会虚增数字 (之前 pad=0.002 时 5 栋
    “补上”的楼全在框外 200 米内, 网格一格没变, 已改掉)。"""
    min_lat, min_lng, max_lat, max_lng = bbox
    want = (min_lng - pad_deg, min_lat - pad_deg,
            max_lng + pad_deg, max_lat + pad_deg)
    names = tile_names_for_bbox(bbox)
    buildings: List[Dict[str, Any]] = []
    used: List[str] = []
    for name in names:
        path = Path(data_dir) / f"{name}.geojson"
        if not path.exists():
            continue
        used.append(name)
        for ring in load_gba_tile(path):
            if not _bbox_intersects(_ring_bbox(ring), want):
                continue
            # 闭合环: 首尾同点; parse_overpass 的 nodes 也是闭合的
            if len(ring) >= 2 and ring[0] == ring[-1]:
                nodes = ring
            else:
                nodes = ring + [ring[0]]
            buildings.append({
                "building": "yes",
                "name": "",
                "levels": 1,  # GBA.ODbLPolygon 没高度字段, 1 层 (约 3 米)
                "interior": None,
                "part": False,
                "nodes": nodes,
                "tags": {"source": "gba"},
                "entrances": [],
                "source": "gba",
            })
    return buildings, used


# ----------------------------------------------------------------------------
#  合并: 只补 OSM 没有的
# ----------------------------------------------------------------------------

def merge_buildings(osm_buildings: List[Dict[str, Any]],
                    gba_buildings: List[Dict[str, Any]]
                    ) -> Tuple[List[Dict[str, Any]], int, int]:
    """OSM 楼 + GBA 楼 -> 合并列表。GBA 楼跟任一 OSM 楼重叠就跳过 (OSM 赢)。
    返回 (merged, added, skipped_dup)。"""
    osm_rings: List[Tuple[Ring, Tuple[float, float, float, float]]] = []
    for b in osm_buildings:
        nodes = b.get("nodes") or []
        if len(nodes) < 3:
            continue
        ring: Ring = [(float(p[0]), float(p[1])) for p in nodes]
        osm_rings.append((ring, _ring_bbox(ring)))
    merged = list(osm_buildings)
    added = 0
    skipped = 0
    for gb in gba_buildings:
        nodes = gb.get("nodes") or []
        if len(nodes) < 3:
            continue
        ring: Ring = [(float(p[0]), float(p[1])) for p in nodes]
        dup = False
        for (oring, obbox) in osm_rings:
            if _rings_overlap(ring, oring, obbox):
                dup = True
                break
        if dup:
            skipped += 1
        else:
            merged.append(gb)
            added += 1
    return merged, added, skipped


def supplement_osm_with_gba(parsed_osm: Dict[str, List[Dict[str, Any]]],
                            bbox: Tuple[float, float, float, float],
                            config: Optional[Dict[str, Any]] = None,
                            verbose: bool = True) -> Dict[str, Any]:
    """把 GBA 楼并进 parsed_osm["buildings"] (就地改, 只补 OSM 没有的)。
    返回 {"enabled", "tiles", "gba_in_bbox", "added", "skipped_dup",
    "osm_before", "total_after"}。任何失败都只记日志、不抛异常、
    parsed_osm 原样不动。"""
    result: Dict[str, Any] = {
        "enabled": False, "tiles": [], "gba_in_bbox": 0, "added": 0,
        "skipped_dup": 0, "osm_before": len(parsed_osm.get("buildings", [])),
        "total_after": len(parsed_osm.get("buildings", [])),
    }
    try:
        data_dir = resolve_data_dir(config)
        names = tile_names_for_bbox(bbox)
        missing = [n for n in names if not (Path(data_dir) / f"{n}.geojson").exists()]
        if len(missing) == len(names):
            if verbose:
                print(f"[gba] 本地无瓦片 {names}, 跳过 "
                      f"(放 {data_dir}/<瓦片>.geojson 即可启用)")
            return result
        gba_buildings, used = gba_buildings_for_bbox(data_dir, bbox)
        result["tiles"] = used
        result["gba_in_bbox"] = len(gba_buildings)
        merged, added, skipped = merge_buildings(
            parsed_osm.get("buildings", []), gba_buildings)
        parsed_osm["buildings"] = merged
        result.update({"enabled": True, "added": added,
                       "skipped_dup": skipped,
                       "total_after": len(merged)})
        if verbose:
            print(f"[gba] 瓦片 {used}: 框内 {len(gba_buildings)} 栋, "
                  f"补 {added} 栋, 去重 {skipped} 栋, "
                  f"楼总数 {result['osm_before']} -> {len(merged)}")
        return result
    except Exception as e:
        if verbose:
            print(f"[gba] WARN: 补充失败, 只用 OSM: {e}")
        return result
