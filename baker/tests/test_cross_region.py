import gzip
import json

import pytest

from baker.cross_region import bake, search
from baker.launcher_worker import main
from baker.route_review import open_index


@pytest.fixture
def packs(tmp_path):
    maps=tmp_path/"regions"
    maps.mkdir()
    rows=[]
    for i,(region,location,center) in enumerate([
        ("城南商业区","万象城",120.0),
        ("西海岸校区","中国海洋大学西海岸校区",120.1),
        ("崂山校区","中国海洋大学崂山校区",120.2),
    ]):
        ident=f"pack-{i:014x}"
        item_i=1+3*i
        text=f"""<osm><bounds minlon="{center-.01}" minlat="35.99" maxlon="{center+.01}" maxlat="36.01"/>
        <node id="{item_i}" lon="{center}" lat="36"><tag k="name" v="{location}"/><tag k="amenity" v="university"/></node>
        <node id="{item_i+1}" lon="{center+.001}" lat="36"><tag k="amenity" v="cafe"/><tag k="name" v="本地路口"/></node>
        <node id="{item_i+2}" lon="{center+.021}" lat="36"><tag k="amenity" v="cafe"/><tag k="name" v="圈外地点"/></node>
        <way id="{item_i+100}"><nd ref="{item_i}"/><nd ref="{item_i+1}"/><tag k="highway" v="footway"/></way></osm>"""
        (maps/(ident+".osm.gz")).write_bytes(gzip.compress(text.encode()))
        rows.append({"city":region,"id":ident,"bbox":[center-.01,35.99,center+.01,36.01]})
    (tmp_path/"regions.json").write_text(json.dumps({"regions":rows},ensure_ascii=False),encoding="utf-8")
    return tmp_path


def _search(packs,area,query,side="origin"):
    return search(dict(region_cache=str(packs),area=area,side=side,query=query))["candidates"]


def _end(packs,area,query):
    return {"area":area,"place":_search(packs,area,query)[0]}


def _request(packs):
    return {"region_cache":str(packs),"duration":8,"output_dir":str(packs/"result"),
            "origin":_end(packs,"城南商业区","万象城"),"destination":_end(packs,"西海岸校区","海洋大学"),
            "skip_confirmed":True,"visual_mode":"subway"}


def test_cross_search_does_not_choose_campus_for_user(packs):
    a=_search(packs,"西海岸校区","中国海洋大学")
    b=_search(packs,"崂山校区","中国海洋大学")
    assert "西海岸" in a[0]["name"] and "崂山" in b[0]["name"]
    assert a[0]["osm"]!=b[0]["osm"]
    cities = [r["area"] for r in _search(packs,"城南商业区","中国海洋大学")]
    assert cities == ["西海岸校区","崂山校区"]


def test_cross_search_excludes_clipped_dependencies(packs):
    assert not _search(packs,"城南商业区","圈外地点")


def test_cross_bake_timeline_real_endpoints_no_middle_claim(packs):
    called=[]
    def draw(endpoint,dest,seconds):
        dest.parent.mkdir(parents=True,exist_ok=True)
        called.append((endpoint[0]["city"],endpoint[1],dest.parent.name,seconds))
    out=bake(_request(packs),lambda _:None,draw=draw)
    raw=json.loads(out.read_text(encoding="utf-8"))
    first,cut,last=raw["legs"]
    assert first["hold"] and first["meters"]==0 and first["scene"]=="0/iso.json"
    assert cut["kind"]=="loading" and cut["mode"]=="cross_region" and cut["visual_mode"]=="subway"
    assert cut["t1"]-cut["t0"]==cut["seconds"]==1.0
    assert "meters" not in cut and "line" not in cut and "scene" not in cut
    assert last["scene"]=="2/iso.json" and last["end"]=="中国海洋大学西海岸校区"
    assert called==[("城南商业区","万象城","0",3.5),("西海岸校区","中国海洋大学西海岸校区","2",3.5)]


def test_cross_bake_declines_missing_consent_and_forged_place(packs):
    req=_request(packs)
    with pytest.raises(ValueError,match="请先确认"):
        bake({**req,"skip_confirmed":False},lambda _:None)
    req["destination"]["place"]["osm"]="1"
    with pytest.raises(ValueError,match="请重选"):
        bake(req,lambda _:None)
    assert not (packs/"result").exists()


def test_cross_bake_same_map_keeps_standard_route(packs):
    req=_request(packs)
    req["destination"]=_end(packs,"城南商业区","本地路口")
    with pytest.raises(ValueError,match="普通路线"):
        bake(req,lambda _:None)
    with open_index(next((packs/"regions").glob("pack-00000000000000*"))) as index:
        stops=[req["origin"]["place"],req["destination"]["place"]]
        assert [x[0] for x in index.select(stops)]==["万象城","本地路口"]


def test_cross_worker_missing_pack_error(packs):
    file=packs/"request.json"
    file.write_text(json.dumps({"action":"cross_search","region_cache":str(packs),"area":"尚未下地图",
                                "side":"destination","query":"万象城"},ensure_ascii=False),encoding="utf-8")
    assert main([str(file)])==1
    assert "请先下载" in json.loads((packs/"result.json").read_text(encoding="utf-8"))["message"]


def _stops(packs, indexes=(0,1,2)):
    endpoints=[_end(packs,area,query) for area,query in [
        ("城南商业区","万象城"),("西海岸校区","海洋大学"),("崂山校区","海洋大学")]]
    return [endpoints[i] for i in indexes]


def _bake_checkpoints(packs, stops, seconds=9):
    output=_request(packs)
    output.update(checkpoints=stops,duration=seconds)
    def draw(_, dest, _seconds):
        dest.parent.mkdir(exist_ok=True,parents=True)
    return json.loads(bake(output,lambda _:None,draw=draw).read_text(encoding="utf-8"))


def test_three_distinct_regions_keep_user_order_and_loading_at_each_gap(packs):
    result=_bake_checkpoints(packs,_stops(packs,(2,0,1)))
    legs=result["legs"]
    assert [a["kind"] for a in legs]==["map","loading","map","loading","map"]
    assert [a["start"] for a in legs[::2]]==["中国海洋大学崂山校区","万象城","中国海洋大学西海岸校区"]
    assert [a["scene"] for a in legs[::2]]==["0/iso.json","2/iso.json","4/iso.json"]
    for a in legs[1::2]:
        assert a["mode"]=="cross_region" and a["visual_mode"]=="subway"
        assert a["seconds"]==1.0 and "meters" not in a and "line" not in a
    assert all(a["t1"]==b["t0"] for a,b in zip(legs,legs[1:]))


def test_nonadjacent_return_to_original_map_is_supported(packs):
    legs=_bake_checkpoints(packs,_stops(packs,(0,1,0)))["legs"]
    assert [a["start"] for a in legs[::2]]==["万象城","中国海洋大学西海岸校区","万象城"]


def test_adjacent_duplicate_after_reorder_is_rejected(packs):
    with pytest.raises(ValueError,match="相邻的两个地点重复"):
        _bake_checkpoints(packs,_stops(packs,(0,1,1,2)))


def test_ten_checkpoints_with_short_play_length_fit_history_limit(packs):
    raw=_bake_checkpoints(packs,_stops(packs,(0,1)*5),seconds=5)
    assert raw["duration"]==19 and len(raw["legs"])==19
    assert all(a["t1"]-a["t0"]==1 for a in raw["legs"])
    assert raw["legs"][-1]["t1"]==raw["duration"]


def test_point_count_limits_prevent_incomplete_or_huge_playbacks(packs):
    for indexes in [(),(0,),(0,1)*6]:
        with pytest.raises(ValueError,match="2 到 10"):
            _bake_checkpoints(packs,_stops(packs,indexes))


def test_multi_area_missing_one_checkpoint_fails_before_drawing(packs):
    req={**_request(packs),"checkpoints":_stops(packs)}
    req["checkpoints"][1]["area"]="丢失地图"
    with pytest.raises(ValueError,match="已下载地图"):
        bake(req,lambda _:None,draw=lambda *_: pytest.fail("partial replay"))
    assert not (packs/"result").exists()


def _pin_stop(lon=120.1002, lat=36.0001, *, osm="11223344556677"):
    return {"area":"西海岸校区","place":{"name":"手标校门","kind":"pin","osm":osm,
                                            "lon":lon,"lat":lat}}


def test_local_candidates_precede_labeled_fallback(packs):
    rows = _search(packs,"崂山校区","本地路口",side="checkpoint")
    assert [r["area"] for r in rows] == ["崂山校区","西海岸校区","城南商业区"]
    assert all(r["name"]=="本地路口" for r in rows)
    assert len({r["osm"] for r in rows})==3


def test_cross_bake_keeps_exact_pin_for_zero_distance_hold(packs):
    point = _pin_stop()
    req={**_request(packs),"checkpoints":[_stops(packs)[0],point]}
    drawn=[]
    def draw(endpoint, dest, _seconds):
        dest.parent.mkdir(parents=True, exist_ok=True)
        drawn.append(endpoint)
    out=bake(req, lambda _:None, draw=draw)
    raw=json.loads(out.read_text(encoding="utf-8"))
    assert drawn[-1][2][3] == (120.1002,36.0001)
    assert raw["legs"][-1]["pin"] == {"lon":120.1002,"lat":36.0001,
                                       "osm":"11223344556677","area":"西海岸校区"}
    assert raw["legs"][-1]["hold"] is True and raw["legs"][-1]["meters"]==0
    assert raw["legs"][1]["kind"]=="loading" and "meters" not in raw["legs"][1]


def test_cross_pin_rejects_points_outside_pack(packs):
    req={**_request(packs),"checkpoints":[_stops(packs)[0],_pin_stop(lon=120.05)]}
    with pytest.raises(ValueError,match="不在.*地图范围"):
        bake(req,lambda _:None,draw=lambda *_: pytest.fail("unverified pin rendered"))


def test_cross_pin_rejects_points_far_from_pedestrian_roads(packs):
    req={**_request(packs),"checkpoints":[_stops(packs)[0],_pin_stop(lat=36.009)]}
    with pytest.raises(ValueError,match="离最近可步行道路"):
        bake(req,lambda _:None,draw=lambda *_: pytest.fail("unverified pin rendered"))


def test_adjacent_pin_duplicate_detected_even_with_different_ids(packs):
    req={**_request(packs),"checkpoints":[_stops(packs)[0],_pin_stop(),_pin_stop(osm="332211")]}
    with pytest.raises(ValueError,match="相邻的两个地点重复"):
        bake(req,lambda _:None,draw=lambda *_: pytest.fail("duplicate rendered"))
