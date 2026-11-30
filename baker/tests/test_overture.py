"""Overture Maps 楼轮廓补充测试 (baker/clients/overture.py)。

只用合成小数据 (不依赖 S3 真数据、不联网); 真数据用 baker 实跑验证。
"""
import json
import os

from baker.clients import overture
from baker.clients.overture import (
    _building_dict,
    _geojson_rings,
    _levels_from_attrs,
    collections_url,
    merge_buildings,
    parse_latest_release,
    proxy_settings_from_env,
    supplement_osm_with_overture,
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


def _ovt_building(nodes):
    return {"building": "yes", "name": "", "levels": 1,
            "interior": None, "part": False, "nodes": nodes,
            "tags": {"source": "overture"}, "entrances": [],
            "source": "overture"}


def _set_env(monkeypatch, mapping):
    """把代理环境变量按 mapping 设置 (没写的删掉), 返回清理函数。"""
    old = {}
    for k in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY"):
        old[k] = os.environ.pop(k, None)
    for k, v in mapping.items():
        os.environ[k] = v
    return old


def _restore_env(old):
    for k, v in old.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


# ------------------------------------------------------------------
#  STAC 版本解析
# ------------------------------------------------------------------

def test_parse_latest_release():
    assert parse_latest_release({"latest": "2026-11-18.0"}) == "2026-11-18.0"
    assert parse_latest_release({"latest": " 2026-10-21.0 "}) == "2026-10-21.0"
    assert parse_latest_release({}) is None
    assert parse_latest_release({"latest": ""}) is None
    assert parse_latest_release({"latest": None}) is None


def test_collections_url():
    assert collections_url("2026-11-18.0") == (
        "https://stac.overturemaps.org/2026-11-18.0/collections.parquet")


# ------------------------------------------------------------------
#  代理处理: 只在配了时才走
# ------------------------------------------------------------------

def test_proxy_settings_no_proxy():
    old = _set_env(None, {})
    try:
        assert proxy_settings_from_env() == {}
    finally:
        _restore_env(old)


def test_proxy_settings_with_userinfo():
    old = _set_env(None, {"https_proxy": "http://user:pass@hatch-egress-proxy:3128"})
    try:
        assert proxy_settings_from_env() == {
            "http_proxy": "http://hatch-egress-proxy:3128",
            "http_proxy_username": "user",
            "http_proxy_password": "pass",
        }
    finally:
        _restore_env(old)


def test_proxy_settings_no_userinfo():
    old = _set_env(None, {"http_proxy": "http://proxy.local:8080"})
    try:
        assert proxy_settings_from_env() == {
            "http_proxy": "http://proxy.local:8080"}
    finally:
        _restore_env(old)


def test_proxy_settings_http_fallback():
    # 只有小写 http_proxy 时也认 (https_proxy 优先)
    old = _set_env(None, {"HTTP_PROXY": "http://u:p@h:3128"})
    try:
        s = proxy_settings_from_env()
        assert s["http_proxy"] == "http://h:3128"
        assert s["http_proxy_username"] == "u"
    finally:
        _restore_env(old)


# ------------------------------------------------------------------
#  楼层推导
# ------------------------------------------------------------------

def test_levels_from_attrs():
    assert _levels_from_attrs(5, None) == 5
    assert _levels_from_attrs(None, 10.0) == 3  # 10 米 / 3 米一层
    assert _levels_from_attrs(None, None) == 1
    assert _levels_from_attrs(0, 9.0) == 3  # num_floors 为 0 时看 height
    assert _levels_from_attrs(0, 0) == 1
    assert _levels_from_attrs("3", None) == 3


# ------------------------------------------------------------------
#  GeoJSON 解析
# ------------------------------------------------------------------

def _gj_polygon():
    ring = [[116.60, 35.40], [116.601, 35.40], [116.601, 35.401],
            [116.60, 35.401], [116.60, 35.40]]
    return json.dumps({"type": "Polygon", "coordinates": [ring]})


def test_geojson_rings_polygon():
    rings = _geojson_rings(_gj_polygon())
    assert len(rings) == 1
    assert rings[0][0] == (116.60, 35.40)
    assert rings[0][-1] == (116.60, 35.40)  # 闭合保留


def test_geojson_rings_multipolygon():
    r1 = [[116.60, 35.40], [116.601, 35.40], [116.601, 35.401],
          [116.60, 35.401], [116.60, 35.40]]
    r2 = [[116.61, 35.41], [116.611, 35.41], [116.611, 35.411],
          [116.61, 35.411], [116.61, 35.41]]
    gj = json.dumps({"type": "MultiPolygon",
                     "coordinates": [[r1], [r2]]})
    rings = _geojson_rings(gj)
    assert len(rings) == 2
    assert rings[1][0] == (116.61, 35.41)


def test_geojson_rings_skips_tiny_and_non_polygon():
    # 1 平米左右的噪声环 + 点要素 -> 全丢
    tiny = [[116.60, 35.40], [116.60001, 35.40], [116.60001, 35.40001],
            [116.60, 35.40001], [116.60, 35.40]]
    assert _geojson_rings(json.dumps(
        {"type": "Polygon", "coordinates": [tiny]})) == []
    assert _geojson_rings(json.dumps(
        {"type": "Point", "coordinates": [116.60, 35.40]})) == []
    assert _geojson_rings("不是 json") == []
    assert _geojson_rings("") == []


def test_building_dict_closes_ring():
    open_ring = [(116.60, 35.40), (116.601, 35.40), (116.601, 35.401),
                 (116.60, 35.401)]
    b = _building_dict(open_ring, 1)
    assert b["nodes"][0] == b["nodes"][-1]
    assert b["levels"] == 1
    assert b["source"] == "overture"
    assert b["name"] == ""


# ------------------------------------------------------------------
#  去重合并 (OSM 赢)
# ------------------------------------------------------------------

def test_merge_identical_is_dup():
    osm = [_osm_building(_square(116.60, 35.40, 0.0005))]
    o = [_ovt_building(_square(116.60, 35.40, 0.0005))]
    merged, added, skipped = merge_buildings(osm, o)
    assert added == 0 and skipped == 1 and len(merged) == 1


def test_merge_far_apart_is_added():
    osm = [_osm_building(_square(116.60, 35.40, 0.0005))]
    o = [_ovt_building(_square(116.65, 35.45, 0.0005))]
    merged, added, skipped = merge_buildings(osm, o)
    assert added == 1 and skipped == 0 and len(merged) == 2
    assert merged[1].get("source") == "overture"


def test_merge_centroid_inside_is_dup():
    # Overture 楼小一点、质心落在 OSM 楼内 -> 重复 (很多楼源自 OSM, 轮廓略有出入)
    osm = [_osm_building(_square(116.60, 35.40, 0.001))]
    o = [_ovt_building(_square(116.60, 35.40, 0.0004))]
    merged, added, skipped = merge_buildings(osm, o)
    assert added == 0 and skipped == 1


def test_merge_osm_buildings_untouched():
    osm = [_osm_building(_square(116.60, 35.40, 0.0005), levels=5)]
    o = [_ovt_building(_square(116.65, 35.45, 0.0005))]
    merged, added, skipped = merge_buildings(osm, o)
    assert merged[0]["levels"] == 5  # OSM 楼的层数不动
    assert merged[1]["levels"] == 1  # Overture 楼默认 1 层


def test_merge_empty_inputs():
    merged, added, skipped = merge_buildings([], [])
    assert (merged, added, skipped) == ([], 0, 0)
    merged, added, skipped = merge_buildings(
        [], [_ovt_building(_square(0, 0, 0.001))])
    assert added == 1


def test_merge_half_vertex_overlap_is_dup():
    # Overture 楼跟 OSM 楼错开一半、过半顶点落进 OSM 楼 -> 重复
    osm = [_osm_building(_square(116.60, 35.40, 0.001))]
    # 中心往右挪半个边长: 4 个顶点里 2 个在 OSM 内 + 质心在内 -> 判重复
    o = [_ovt_building(_square(116.601, 35.40, 0.001))]
    merged, added, skipped = merge_buildings(osm, o)
    assert added == 0 and skipped == 1


# ------------------------------------------------------------------
#  supplement 钩子: 关掉 / 永不抛异常
# ------------------------------------------------------------------

def test_supplement_env_off_leaves_osm_alone():
    old_env = os.environ.get("LIFELOG_OVERTURE")
    os.environ["LIFELOG_OVERTURE"] = "off"
    try:
        parsed = {"buildings": [_osm_building(_square(116.60, 35.40, 0.0005))],
                  "roads": []}
        info = supplement_osm_with_overture(parsed, (35.39, 116.57, 35.42, 116.62))
        assert info["enabled"] is False
        assert info["added"] == 0
        assert len(parsed["buildings"]) == 1  # OSM 原样不动
    finally:
        if old_env is None:
            os.environ.pop("LIFELOG_OVERTURE", None)
        else:
            os.environ["LIFELOG_OVERTURE"] = old_env


def test_supplement_config_disabled_leaves_osm_alone():
    parsed = {"buildings": [_osm_building(_square(116.60, 35.40, 0.0005))],
              "roads": []}
    info = supplement_osm_with_overture(
        parsed, (35.39, 116.57, 35.42, 116.62),
        config={"overture": {"enabled": False}})
    assert info["enabled"] is False
    assert len(parsed["buildings"]) == 1


def test_supplement_remote_failure_never_raises(monkeypatch):
    # 远程查询抛异常 (断网/STAC 挂了): 也不许抛异常、OSM 原样不动
    def boom(*a, **k):
        raise RuntimeError("网络断了")
    monkeypatch.setattr(overture, "overture_buildings_for_bbox", boom)
    parsed = {"buildings": [_osm_building(_square(116.60, 35.40, 0.0005))],
              "roads": []}
    info = supplement_osm_with_overture(parsed, (35.39, 116.57, 35.42, 116.62))
    assert info["enabled"] is False
    assert len(parsed["buildings"]) == 1


# ------------------------------------------------------------------
#  碎片过滤 (<30 平米的 AI 提取噪声) 与 Overture 内部重叠去重
# ------------------------------------------------------------------

def test_geojson_rings_skips_under_30m2_fragment():
    # 约 16 平米的碎片 (0.00004 度边长) -> 丢掉; 约 100 平米的楼留着
    frag = [[116.60, 35.40], [116.60004, 35.40], [116.60004, 35.40004],
            [116.60, 35.40004], [116.60, 35.40]]
    assert _geojson_rings(json.dumps(
        {"type": "Polygon", "coordinates": [frag]})) == []
    house = [[116.60, 35.40], [116.6001, 35.40], [116.6001, 35.4001],
             [116.60, 35.4001], [116.60, 35.40]]
    assert len(_geojson_rings(json.dumps(
        {"type": "Polygon", "coordinates": [house]}))) == 1


def test_merge_overture_overlap_keeps_larger():
    # 一栋楼被 AI 拆成一大一小两个重叠轮廓 -> 只留大的, 不画两遍
    big = _ovt_building(_square(116.60, 35.40, 0.001))
    small = _ovt_building(_square(116.60, 35.40, 0.0004))
    merged, added, skipped = merge_buildings([], [big, small])
    assert added == 1 and skipped == 1 and len(merged) == 1
    assert merged[0] is big


def test_merge_overture_overlap_small_first_still_keeps_larger():
    # 输入顺序反过来 (小的先到) 也一样: 大的赢
    big = _ovt_building(_square(116.60, 35.40, 0.001))
    small = _ovt_building(_square(116.60, 35.40, 0.0004))
    merged, added, skipped = merge_buildings([], [small, big])
    assert added == 1 and skipped == 1 and len(merged) == 1
    assert merged[0] is big


def test_merge_overture_adjacent_both_kept():
    # 紧贴但不重叠的两栋楼都留着 (包围盒挨着不算重叠)
    a = _ovt_building(_square(116.60, 35.40, 0.001))
    b = _ovt_building(_square(116.603, 35.40, 0.001))
    merged, added, skipped = merge_buildings([], [a, b])
    assert added == 2 and skipped == 0 and len(merged) == 2
