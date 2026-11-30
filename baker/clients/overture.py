"""Overture Maps 楼轮廓补充

只补 OSM 缺的楼: Overture Maps (Linux 基金会开放地图项目) 的楼数据放在
公开的亚马逊 S3 桶里, 不用 key、不用注册。DuckDB 远程按 bake bbox 查出
楼轮廓, 去掉跟 OSM 楼重叠的, 剩下的并进 parsed_osm["buildings"]。
OSM 有的楼不动, Overture 只补缺的。

数据: s3://overturemaps-us-west-2/release/<版本>/theme=buildings/
      type=building/*.parquet (全量约 277GB, 绝不能下)。
版本每次现查 STAC (https://stac.overturemaps.org/catalog.json 的
"latest"), 桶里只留最近 2 版, 不能写死。
查法: 先读 STAC 的 collections.parquet 找覆盖 bbox 的 part 文件 (通常
1 个), 再对这 1-2 个文件按 bbox 列过滤 + ST_Intersects 精确取轮廓
(ST_AsGeoJSON)。DuckDB 只拉文件头和相关 row group, 不用下全量。

高度: Overture 的楼基本没 height/num_floors (济宁框 0 栋有), levels
默认 1 (约 3 米/层); 有 num_floors 的用它的, 有 height 的按 height/3 估。
名字全空, 万达等地标的名字还得靠 OSM 或高德 POI 来贴。

依赖: duckdb (pip install duckdb; 没装就跳过, 只记日志, 绝不影响烘焙)。
代理: DuckDB 解析不了带用户名密码的代理地址, 只有在环境变量里配了
代理时才拆成三行设 (http_proxy + http_proxy_username +
http_proxy_password, 密码只从环境变量读); 没代理的机器 (如用户电脑
直连外网) 一步都不用做。
查询偶发失败自动重试 (最多 3 次)。

依赖: duckdb + 标准库 (json/math/os/urllib)。没装 shapely 也能跑。
"""
import json
import math
import os
import time
import urllib.request
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

STAC_CATALOG_URL = "https://stac.overturemaps.org/catalog.json"
S3_REGION = "us-west-2"
S3_BUCKET = "overturemaps-us-west-2"
# 太小的多边形当噪声丢掉 (平方米, 投影坐标下算): Overture 的楼是
# 卫星图 AI 提取的, 框里有几十栋 <30 平米的碎片, 不是真楼
MIN_AREA_M2 = 30.0
# 去重阈值: Overture 楼的顶点落进某栋 OSM 楼的比例超过这个就当重复
DUP_VERTEX_FRAC = 0.5
# 查询重试次数 / 间隔 (秒)
MAX_TRIES = 3
RETRY_SLEEP_S = 3.0

Ring = List[Tuple[float, float]]  # [(lng, lat), ...] 闭合环


# ----------------------------------------------------------------------------
#  纯 Python 多边形工具 (没 shapely 也能跑; 跟 GBA 那套同款判据)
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


def _ring_bbox(ring: Ring) -> Tuple[float, float, float, float]:
    """(min_lng, min_lat, max_lng, max_lat)。"""
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    return (min(xs), min(ys), max(xs), max(ys))


def _bbox_intersects(a: Tuple[float, float, float, float],
                     b: Tuple[float, float, float, float]) -> bool:
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


def _polygon_area_deg2(ring: Ring) -> float:
    """鞋带公式算面积 (平方度)。"""
    s = 0.0
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        s += x1 * y2 - x2 * y1
    return abs(s) * 0.5


# 4 平米换算成平方度 (赤道近似, 只当噪声阈值)
DEG2_MIN_AREA = MIN_AREA_M2 / (111319.49 ** 2)


def _rings_overlap(ovt_ring: Ring, osm_ring: Ring,
                   osm_bbox: Tuple[float, float, float, float]) -> bool:
    """Overture 楼是不是跟某栋 OSM 楼重复。判据 (任一成立即重复):
    - Overture 质心落在 OSM 楼内;
    - OSM 楼任一顶点落在 Overture 楼内;
    - Overture 楼过半顶点落在 OSM 楼内。"""
    ob = _ring_bbox(ovt_ring)
    if not _bbox_intersects(ob, osm_bbox):
        return False
    cx, cy = _ring_centroid(ovt_ring)
    if _point_in_polygon(cx, cy, osm_ring):
        return True
    for (x, y) in osm_ring:
        if _point_in_polygon(x, y, ovt_ring):
            return True
    inside = 0
    total = 0
    for (x, y) in ovt_ring:
        total += 1
        if _point_in_polygon(x, y, osm_ring):
            inside += 1
    return total > 0 and inside / total > DUP_VERTEX_FRAC


def _levels_from_attrs(num_floors: Any, height: Any) -> int:
    """楼层数: 有 num_floors 用它; 有 height 按 3 米一层估; 都没有默认 1。"""
    try:
        if num_floors is not None and float(num_floors) > 0:
            return max(1, int(round(float(num_floors))))
    except (TypeError, ValueError):
        pass
    try:
        if height is not None and float(height) > 0:
            return max(1, int(round(float(height) / 3.0)))
    except (TypeError, ValueError):
        pass
    return 1


# ----------------------------------------------------------------------------
#  STAC: 现查最新 release
# ----------------------------------------------------------------------------

def parse_latest_release(catalog: Dict[str, Any]) -> Optional[str]:
    """STAC catalog.json -> "latest" 字段 (如 "2026-11-18.0")。"""
    latest = catalog.get("latest")
    if isinstance(latest, str) and latest.strip():
        return latest.strip()
    return None


def get_latest_release(timeout: float = 30.0) -> Optional[str]:
    """现查 STAC 拿最新 release 号。失败返回 None (调用方据此跳过)。"""
    last_err: Optional[Exception] = None
    for _ in range(MAX_TRIES):
        try:
            req = urllib.request.Request(
                STAC_CATALOG_URL,
                headers={"User-Agent": "LifeLogRPG/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                catalog = json.load(resp)
            release = parse_latest_release(catalog)
            if release:
                return release
            return None
        except Exception as e:  # noqa: BLE001 - 网络失败就重试/跳过
            last_err = e
            time.sleep(RETRY_SLEEP_S)
    print(f"[overture] WARN: STAC 查不到最新版本, 跳过: {last_err}")
    return None


# ----------------------------------------------------------------------------
#  DuckDB 连接 (代理只在配了时才处理)
# ----------------------------------------------------------------------------

def proxy_settings_from_env() -> Dict[str, str]:
    """环境变量里的代理 -> DuckDB 要设的三行 (没代理返回空字典)。
    DuckDB 解析不了 user:pass@host 形式的代理地址, 必须拆开设。"""
    proxy = (os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
             or os.environ.get("http_proxy") or os.environ.get("HTTP_PROXY"))
    if not proxy:
        return {}
    try:
        u = urlparse(proxy)
    except Exception:  # noqa: BLE001 - 解析失败就当没代理
        return {}
    if not u.hostname or not u.port:
        return {}
    settings = {"http_proxy": f"http://{u.hostname}:{u.port}"}
    if u.username:
        settings["http_proxy_username"] = u.username
    if u.password:
        settings["http_proxy_password"] = u.password
    return settings


def _connect_duckdb():
    """建 DuckDB 连接 (LOAD httpfs + spatial, 设 region 和代理)。
    duckdb 没装返回 None。"""
    try:
        import duckdb
    except ImportError:
        print("[overture] 未装 duckdb (pip install duckdb), 跳过楼补充")
        return None
    con = duckdb.connect()
    for key, val in proxy_settings_from_env().items():
        con.execute(f"SET {key}='{val}'")
    con.execute("LOAD httpfs;")
    con.execute("LOAD spatial;")
    con.execute(f"SET s3_region='{S3_REGION}'")
    return con


def _query_with_retry(con, sql: str, verbose: bool = True):
    """DuckDB 查询, 偶发网络失败自动重试 (最多 MAX_TRIES 次)。"""
    last_err: Optional[Exception] = None
    for i in range(MAX_TRIES):
        try:
            return con.execute(sql).fetchall()
        except Exception as e:  # noqa: BLE001 - 网络失败就重试
            last_err = e
            if verbose:
                print(f"[overture] 查询第 {i + 1} 次失败, 重试: {str(e)[:120]}")
            time.sleep(RETRY_SLEEP_S)
    raise last_err  # type: ignore[misc]


# ----------------------------------------------------------------------------
#  远程按框查楼
# ----------------------------------------------------------------------------

def collections_url(release: str) -> str:
    return f"https://stac.overturemaps.org/{release}/collections.parquet"


def files_for_bbox(con, release: str,
                   bbox: Tuple[float, float, float, float]) -> List[str]:
    """STAC 的 collections.parquet 里找覆盖 bbox 的 building part 文件
    (s3://... 地址, 通常 1 个, 跨分区时 2 个)。
    bbox: (min_lat, min_lng, max_lat, max_lng)。"""
    min_lat, min_lng, max_lat, max_lng = bbox
    coll = collections_url(release)
    sql = (f"SELECT assets.aws.alternate.s3.href AS s3url "
           f"FROM read_parquet('{coll}') "
           f"WHERE collection='building' "
           f"AND bbox.xmin<={max_lng} AND bbox.xmax>={min_lng} "
           f"AND bbox.ymin<={max_lat} AND bbox.ymax>={min_lat}")
    rows = _query_with_retry(con, sql)
    return [r[0] for r in rows if r and r[0]]


def _geojson_rings(geojson_text: str) -> List[Ring]:
    """GeoJSON Polygon/MultiPolygon -> 外环列表 (WGS84 度, 闭合)。
    洞忽略 (栅格化本来就按外环填)。太小的环 (< 4 平米) 丢掉。"""
    try:
        geom = json.loads(geojson_text)
    except (TypeError, ValueError):
        return []
    gtype = geom.get("type", "")
    coords = geom.get("coordinates") or []
    polys: List[Any] = []
    if gtype == "Polygon":
        polys = [coords] if coords else []
    elif gtype == "MultiPolygon":
        polys = [p for p in coords if p]
    else:
        return []
    rings: List[Ring] = []
    for poly in polys:
        if not poly:
            continue
        outer = poly[0]
        if len(outer) < 4:  # 至少 3 个不同点 + 闭合点
            continue
        ring: Ring = [(float(p[0]), float(p[1])) for p in outer
                      if len(p) >= 2]
        if len(ring) < 4:
            continue
        if _polygon_area_deg2(ring) < DEG2_MIN_AREA:
            continue
        rings.append(ring)
    return rings


def _building_dict(ring: Ring, levels: int) -> Dict[str, Any]:
    """一栋楼转成 parse_overpass 的 building 形状。"""
    if len(ring) >= 2 and ring[0] == ring[-1]:
        nodes = ring
    else:
        nodes = ring + [ring[0]]
    return {
        "building": "yes",
        "name": "",
        "levels": levels,
        "interior": None,
        "part": False,
        "nodes": nodes,
        "tags": {"source": "overture"},
        "entrances": [],
        "source": "overture",
    }


def overture_buildings_for_bbox(
        bbox: Tuple[float, float, float, float],
        release: Optional[str] = None,
        verbose: bool = True) -> Tuple[List[Dict[str, Any]], List[str], str]:
    """bbox (min_lat, min_lng, max_lat, max_lng) 内的 Overture 楼, 转成
    parse_overpass 的 building 形状。返回 (buildings, 用到的 part 文件名,
    release)。任何失败返回 ([], [], release 或 "")。
    跨 part 文件的同一栋楼按 Overture id 去重。"""
    min_lat, min_lng, max_lat, max_lng = bbox
    if release is None:
        release = get_latest_release()
    if not release:
        return [], [], ""
    con = _connect_duckdb()
    if con is None:
        return [], [], release
    try:
        files = files_for_bbox(con, release, bbox)
        if not files:
            if verbose:
                print(f"[overture] {release}: 框内无 part 文件, 跳过")
            return [], [], release
        buildings: List[Dict[str, Any]] = []
        seen_ids: set = set()
        used: List[str] = []
        for f in files:
            sql = (f"SELECT id, ST_AsGeoJSON(geometry) AS g, "
                   f"num_floors, height FROM read_parquet('{f}') "
                   f"WHERE bbox.xmin<={max_lng} AND bbox.xmax>={min_lng} "
                   f"AND bbox.ymin<={max_lat} AND bbox.ymax>={min_lat} "
                   f"AND ST_Intersects(geometry, ST_MakeEnvelope("
                   f"{min_lng},{min_lat},{max_lng},{max_lat}))")
            rows = _query_with_retry(con, sql, verbose=verbose)
            used.append(f.rsplit("/", 1)[-1][:40])
            for (oid, g, nf, h) in rows:
                if oid is not None:
                    if oid in seen_ids:
                        continue
                    seen_ids.add(oid)
                for ring in _geojson_rings(g or ""):
                    # ST_Intersects 已精确裁过, 这里再按 bbox 拦一道
                    if not _bbox_intersects(
                            _ring_bbox(ring),
                            (min_lng, min_lat, max_lng, max_lat)):
                        continue
                    buildings.append(_building_dict(
                        ring, _levels_from_attrs(nf, h)))
        return buildings, used, release
    except Exception as e:  # noqa: BLE001 - 任何失败都只记日志、不抛异常
        if verbose:
            print(f"[overture] WARN: 远程查询失败, 只用 OSM: {str(e)[:200]}")
        return [], [], release or ""
    finally:
        try:
            con.close()
        except Exception:  # noqa: BLE001 - 关闭失败忽略
            pass


# ----------------------------------------------------------------------------
#  合并: 只补 OSM 没有的
# ----------------------------------------------------------------------------

def merge_buildings(osm_buildings: List[Dict[str, Any]],
                    overture_buildings: List[Dict[str, Any]]
                    ) -> Tuple[List[Dict[str, Any]], int, int]:
    """OSM 楼 + Overture 楼 -> 合并列表。Overture 楼跟任一 OSM 楼重叠
    就跳过 (OSM 赢); Overture 楼之间重叠也只留一栋 (大的赢, 小的
    当重复丢掉 - AI 提取常把一栋楼拆成一大一小两个重叠轮廓)。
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
    # 大楼先加: 重叠时大的赢, 小的后到直接判重复
    candidates = []
    for ob in overture_buildings:
        nodes = ob.get("nodes") or []
        if len(nodes) < 3:
            continue
        ring: Ring = [(float(p[0]), float(p[1])) for p in nodes]
        candidates.append((_polygon_area_deg2(ring), ob, ring))
    candidates.sort(key=lambda t: -t[0])
    added_rings: List[Tuple[Ring, Tuple[float, float, float, float]]] = []
    for _area, ob, ring in candidates:
        dup = False
        for (oring, obbox) in osm_rings:
            if _rings_overlap(ring, oring, obbox):
                dup = True
                break
        if dup:
            skipped += 1
            continue
        for (aring, abbox) in added_rings:
            if (_rings_overlap(ring, aring, abbox)
                    or _rings_overlap(aring, ring, _ring_bbox(ring))):
                dup = True
                break
        if dup:
            skipped += 1
            continue
        merged.append(ob)
        added_rings.append((ring, _ring_bbox(ring)))
        added += 1
    return merged, added, skipped


def supplement_osm_with_overture(
        parsed_osm: Dict[str, List[Dict[str, Any]]],
        bbox: Tuple[float, float, float, float],
        config: Optional[Dict[str, Any]] = None,
        verbose: bool = True) -> Dict[str, Any]:
    """把 Overture 楼并进 parsed_osm["buildings"] (就地改, 只补 OSM 没有的)。
    返回 {"enabled", "release", "files", "overture_in_bbox", "added",
    "skipped_dup", "osm_before", "total_after"}。任何失败都只记日志、
    不抛异常、parsed_osm 原样不动。
    关掉办法: config["overture"]["enabled"] = False, 或环境变量
    LIFELOG_OVERTURE=off。"""
    result: Dict[str, Any] = {
        "enabled": False, "release": "", "files": [],
        "overture_in_bbox": 0, "added": 0, "skipped_dup": 0,
        "osm_before": len(parsed_osm.get("buildings", [])),
        "total_after": len(parsed_osm.get("buildings", [])),
    }
    try:
        if os.environ.get("LIFELOG_OVERTURE", "").lower() == "off":
            return result
        if config:
            ovt_cfg = config.get("overture") or {}
            if ovt_cfg.get("enabled") is False:
                return result
        overture_buildings, used, release = overture_buildings_for_bbox(
            bbox, verbose=verbose)
        result["release"] = release
        result["files"] = used
        if not overture_buildings:
            return result
        result["overture_in_bbox"] = len(overture_buildings)
        merged, added, skipped = merge_buildings(
            parsed_osm.get("buildings", []), overture_buildings)
        parsed_osm["buildings"] = merged
        result.update({"enabled": True, "added": added,
                       "skipped_dup": skipped,
                       "total_after": len(merged)})
        if verbose:
            print(f"[overture] {release} {used}: 框内 {len(overture_buildings)} 栋, "
                  f"补 {added} 栋, 去重 {skipped} 栋, "
                  f"楼总数 {result['osm_before']} -> {len(merged)}")
        return result
    except Exception as e:  # noqa: BLE001 - 任何失败都只记日志、不抛异常
        if verbose:
            print(f"[overture] WARN: 补充失败, 只用 OSM: {str(e)[:200]}")
        return result
