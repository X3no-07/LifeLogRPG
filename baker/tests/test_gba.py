"""GBA 楼轮廓补充测试 (baker/clients/gba.py)。

只用合成小数据 (不依赖 171MB 真瓦片); 真瓦片用 baker 实跑验证。
"""
import json
import math

from baker.clients import gba
from baker.clients.gba import (
    tile_name_for_lon_lat,
    tile_names_for_bbox,
    mercator_to_wgs84,
    merge_buildings,
    supplement_osm_with_gba,
    gba_buildings_for_bbox,
)


def _square(cx, cy, half):
    """闭合正方形环 [(lng, lat)...], 首尾同点。"""
    return [(cx - half, cy - half), (cx + half, cy - half),
            (cx + half, cy + half), (cx - half, cy + half),
            (cx - half, cy - half)]


def _osm_building(nodes, levels=2):
    return {"building": "yes", "name": "", "levels": levels,
            "interior": None, "part": False, "nodes": nodes,
            "tags": {}, "entrances": []}


def _gba_building(nodes):
    return {"building": "yes", "name": "", "levels": 1,
            "interior": None, "part": False, "nodes": nodes,
            "tags": {"source": "gba"}, "entrances": [], "source": "gba"}


# ------------------------------------------------------------------
#  瓦片名
# ------------------------------------------------------------------

def test_tile_name_jining():
    # 济宁齐鑫花园 116.616E, 35.406N -> 经度 115-120, 纬度 35-40
    assert tile_name_for_lon_lat(116.616, 35.406) == "e115_n40_e120_n35"


def test_tile_name_qingdao():
    # 青岛 120.4E, 36.1N -> 经度 120-125, 纬度 35-40
    assert tile_name_for_lon_lat(120.4, 36.1) == "e120_n40_e125_n35"


def test_tile_name_negative():
    assert tile_name_for_lon_lat(-73.9, 40.7) == "w075_n45_w070_n40"
    assert tile_name_for_lon_lat(-0.1, -0.1) == "w005_n00_e000_s05"


def test_tile_names_for_bbox_single():
    names = tile_names_for_bbox((35.39, 116.57, 35.42, 116.62))
    assert names == ["e115_n40_e120_n35"]


def test_tile_names_for_bbox_crossing():
    # 跨 120° 线: 两块瓦片
    names = tile_names_for_bbox((35.39, 119.98, 35.42, 120.02))
    assert names == ["e115_n40_e120_n35", "e120_n40_e125_n35"]


# ------------------------------------------------------------------
#  坐标转换
# ------------------------------------------------------------------

def test_mercator_roundtrip():
    lng, lat = 116.616137, 35.406028
    # 正向: 度 -> 米 (标准 Web Mercator)
    x = math.radians(lng) * gba.EARTH_R
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * gba.EARTH_R
    lng2, lat2 = mercator_to_wgs84(x, y)
    assert abs(lng2 - lng) < 1e-9
    assert abs(lat2 - lat) < 1e-9


def test_mercator_known_values():
    # (0, 0) -> (0, 0); 经度 116.6E 约 1298 万米
    lng, lat = mercator_to_wgs84(0.0, 0.0)
    assert abs(lng) < 1e-9 and abs(lat) < 1e-9
    lng, _ = mercator_to_wgs84(12909823.5, 4433153.0)
    assert 115.9 < lng < 116.1


# ------------------------------------------------------------------
#  去重合并
# ------------------------------------------------------------------

def test_merge_identical_is_dup():
    osm = [_osm_building(_square(116.60, 35.40, 0.0005))]
    g = [_gba_building(_square(116.60, 35.40, 0.0005))]
    merged, added, skipped = merge_buildings(osm, g)
    assert added == 0 and skipped == 1 and len(merged) == 1


def test_merge_far_apart_is_added():
    osm = [_osm_building(_square(116.60, 35.40, 0.0005))]
    g = [_gba_building(_square(116.65, 35.45, 0.0005))]
    merged, added, skipped = merge_buildings(osm, g)
    assert added == 1 and skipped == 0 and len(merged) == 2
    assert merged[1].get("source") == "gba"


def test_merge_centroid_inside_is_dup():
    # GBA 楼小一点、质心落在 OSM 楼内 -> 重复 (GBA 很多楼源自 OSM, 轮廓略有出入)
    osm = [_osm_building(_square(116.60, 35.40, 0.001))]
    g = [_gba_building(_square(116.60, 35.40, 0.0004))]
    merged, added, skipped = merge_buildings(osm, g)
    assert added == 0 and skipped == 1


def test_merge_osm_buildings_untouched():
    osm = [_osm_building(_square(116.60, 35.40, 0.0005), levels=5)]
    g = [_gba_building(_square(116.65, 35.45, 0.0005))]
    merged, added, skipped = merge_buildings(osm, g)
    assert merged[0]["levels"] == 5  # OSM 楼的层数不动
    assert merged[1]["levels"] == 1  # GBA 楼默认 1 层


def test_merge_empty_inputs():
    merged, added, skipped = merge_buildings([], [])
    assert (merged, added, skipped) == ([], 0, 0)
    merged, added, skipped = merge_buildings([], [_gba_building(_square(0, 0, 0.001))])
    assert added == 1


# ------------------------------------------------------------------
#  瓦片读取 (合成小 GeoJSON)
# ------------------------------------------------------------------

def _write_tile(tmp_path, features):
    p = tmp_path / "e000_n05_e005_n00.geojson"
    p.write_text(json.dumps({"type": "FeatureCollection",
                             "features": features}), encoding="utf-8")
    return tmp_path


def _poly_feature(coords_m, props=None):
    return {"type": "Feature",
            "properties": props or {"source": "microsoft", "id": "1"},
            "geometry": {"type": "Polygon", "coordinates": [coords_m]}}


def test_load_tile_mercator_polygon(tmp_path):
    # 赤道附近 10x10 米的小楼 (米制, x 约 1290 万米才不像度数):
    # 经度上 10 米 = 10/111319.49 度 (赤道 1° 经度正好 111319.49 米)
    x0, y0 = 12909823.0, 0.0
    ring_m = [[x0, y0], [x0 + 10.0, y0], [x0 + 10.0, y0 + 10.0],
              [x0, y0 + 10.0], [x0, y0]]
    _write_tile(tmp_path, [_poly_feature(ring_m)])
    rings = gba.load_gba_tile(tmp_path / "e000_n05_e005_n00.geojson")
    assert len(rings) == 1
    assert len(rings[0]) == 5
    assert abs((rings[0][1][0] - rings[0][0][0]) - 10.0 / 111319.49) < 1e-9
    assert abs((rings[0][2][1] - rings[0][0][1]) - 10.0 / 111319.49) < 1e-9
    # 经度约 116° (12909823 米 / 地球半径, 转度)
    assert 115.9 < rings[0][0][0] < 116.1


def test_load_tile_degrees_treated_as_degrees(tmp_path):
    # 有些文件看着像度数: 直接当度数用, 不转换
    ring_deg = [[0.0, 0.0], [0.001, 0.0], [0.001, 0.001], [0.0, 0.001],
                [0.0, 0.0]]
    _write_tile(tmp_path, [_poly_feature(ring_deg)])
    rings = gba.load_gba_tile(tmp_path / "e000_n05_e005_n00.geojson")
    assert len(rings) == 1
    assert abs(rings[0][1][0] - 0.001) < 1e-12


def test_load_tile_skips_tiny_and_non_polygon(tmp_path):
    # 济宁附近 (米制): 1 平米的噪声环、一个点、一栋 20x20 米的楼 (MultiPolygon)
    x0, y0 = 12909823.0, 4433153.0
    tiny = [[x0, y0], [x0 + 1.0, y0], [x0 + 1.0, y0 + 1.0], [x0, y0 + 1.0],
            [x0, y0]]  # 1 平米
    point = {"type": "Feature", "properties": {},
             "geometry": {"type": "Point", "coordinates": [x0, y0]}}
    multi = {"type": "Feature", "properties": {},
             "geometry": {"type": "MultiPolygon",
                          "coordinates": [[[[x0, y0], [x0 + 20.0, y0],
                                            [x0 + 20.0, y0 + 20.0],
                                            [x0, y0 + 20.0],
                                            [x0, y0]]]]}}
    _write_tile(tmp_path, [_poly_feature(tiny), point, multi])
    rings = gba.load_gba_tile(tmp_path / "e000_n05_e005_n00.geojson")
    assert len(rings) == 1  # 只有 MultiPolygon 那栋 (400 平米)


def test_gba_buildings_for_bbox_filters(tmp_path):
    # 两栋楼: 一栋在框内, 一栋在框外 1 度远 (框 0.001-0.002° 在瓦片 e000_n05_e005_n00 内)
    near = [[167.0, 167.0], [177.0, 167.0], [177.0, 177.0], [167.0, 177.0],
            [167.0, 167.0]]
    far = [[100000.0, 0.0], [100010.0, 0.0], [100010.0, 10.0],
           [100000.0, 10.0], [100000.0, 0.0]]
    _write_tile(tmp_path, [_poly_feature(near), _poly_feature(far)])
    buildings, used = gba_buildings_for_bbox(tmp_path, (0.001, 0.001, 0.002, 0.002))
    assert used == ["e000_n05_e005_n00"]
    assert len(buildings) == 1
    assert buildings[0]["levels"] == 1
    assert buildings[0]["source"] == "gba"


def test_gba_buildings_missing_tile(tmp_path):
    buildings, used = gba_buildings_for_bbox(tmp_path, (35.39, 116.57, 35.42, 116.62))
    assert buildings == [] and used == []


def test_gba_buildings_outside_bbox_excluded(tmp_path):
    # 回归: 框外 200 米内的楼不能算进来 (之前 pad=0.002 时 5 栋“补上”的楼
    # 全在框外, 网格一格没变)。框是经纬度 0.001-0.002° (赤道附近约 111-222 米),
    # 楼放在 x=467 米处 (约 0.0042°, 离框边 245 米)。
    outside = [[467.0, 167.0], [477.0, 167.0], [477.0, 177.0],
               [467.0, 177.0], [467.0, 167.0]]
    _write_tile(tmp_path, [_poly_feature(outside)])
    buildings, used = gba_buildings_for_bbox(tmp_path, (0.001, 0.001, 0.002, 0.002))
    assert used == ["e000_n05_e005_n00"]
    assert buildings == []  # 严格框外, 不算


# ------------------------------------------------------------------
#  supplement 钩子: 永不抛异常
# ------------------------------------------------------------------

def test_supplement_missing_tile_leaves_osm_alone(tmp_path):
    parsed = {"buildings": [_osm_building(_square(116.60, 35.40, 0.0005))],
              "roads": []}
    info = supplement_osm_with_gba(parsed, (35.39, 116.57, 35.42, 116.62),
                                   config={"gba": {"data_dir": str(tmp_path)}})
    assert info["enabled"] is False
    assert info["added"] == 0
    assert len(parsed["buildings"]) == 1  # OSM 原样不动


def test_supplement_merges_and_reports(tmp_path):
    # 合成瓦片: 一栋跟 OSM 重合, 一栋新的
    def m(lng, lat):
        x = math.radians(lng) * gba.EARTH_R
        y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * gba.EARTH_R
        return [x, y]
    cx, cy = 116.60, 35.40
    dup = [[*m(cx - 0.0005, cy - 0.0005)], [*m(cx + 0.0005, cy - 0.0005)],
           [*m(cx + 0.0005, cy + 0.0005)], [*m(cx - 0.0005, cy + 0.0005)],
           [*m(cx - 0.0005, cy - 0.0005)]]
    nx, ny = 116.61, 35.41  # 框内 (35.39-35.42, 116.57-116.62), 离 OSM 楼约 1 公里
    new = [[*m(nx - 0.0005, ny - 0.0005)], [*m(nx + 0.0005, ny - 0.0005)],
           [*m(nx + 0.0005, ny + 0.0005)], [*m(nx - 0.0005, ny + 0.0005)],
           [*m(nx - 0.0005, ny - 0.0005)]]
    _write_tile(tmp_path, [_poly_feature(dup), _poly_feature(new)])
    import shutil
    shutil.move(str(tmp_path / "e000_n05_e005_n00.geojson"),
                str(tmp_path / "e115_n40_e120_n35.geojson"))
    parsed = {"buildings": [_osm_building(_square(cx, cy, 0.0005))],
              "roads": []}
    info = supplement_osm_with_gba(parsed, (35.39, 116.57, 35.42, 116.62),
                                   config={"gba": {"data_dir": str(tmp_path)}})
    assert info["enabled"] is True
    assert info["osm_before"] == 1
    assert info["added"] == 1
    assert info["skipped_dup"] == 1
    assert info["total_after"] == 2
    assert len(parsed["buildings"]) == 2


def test_supplement_corrupt_tile_never_raises(tmp_path):
    (tmp_path / "e115_n40_e120_n35.geojson").write_text("{不是 json",
                                                        encoding="utf-8")
    parsed = {"buildings": [_osm_building(_square(116.60, 35.40, 0.0005))],
              "roads": []}
    info = supplement_osm_with_gba(parsed, (35.39, 116.57, 35.42, 116.62),
                                   config={"gba": {"data_dir": str(tmp_path)}})
    assert info["enabled"] is False
    assert len(parsed["buildings"]) == 1  # 坏瓦片也不动 OSM
