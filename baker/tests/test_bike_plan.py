from xml.etree import ElementTree as ET

import pytest

from baker import launcher_worker
from baker.multimodal import plan_legs


def corridor(bike_m=1100, mountain="footway"):
    root=ET.Element("osm")
    offsets=[0,420,420+bike_m,640+bike_m]
    coords = [(120+m/90000,36.0) for m in offsets]
    for i,(x,y) in enumerate(coords,1):
        ET.SubElement(root,"node",id=str(i),lon=str(x),lat=str(y))
    for i,kind in enumerate((mountain,"residential","footway"),1):
        way=ET.SubElement(root,"way",id=str(i+10))
        ET.SubElement(way,"nd",ref=str(i))
        ET.SubElement(way,"nd",ref=str(i+1))
        ET.SubElement(way,"tag",k="highway",v=kind)
    return root, [("山顶",(1,"node",1,coords[0],"viewpoint")),
                  ("广场",(1,"node",4,coords[-1],"square"))]


def check(root, hits):
    return plan_legs(root,"从山顶骑车到广场。",hits,["bicycling"])


def test_two_connectors_longer_than_previous_cap():
    root,hits=corridor()
    legs=check(root,hits)
    assert [s["mode"] for s in legs]==["walking","bicycling","walking"]
    assert legs[0]["meters"]>400 and legs[2]["meters"]>200
    assert [[p["osm_node"] for p in item["plan"]["waypoints"]] for item in legs]==[[1,2],[2,3],[3,4]]
    assert legs[0]["connection"]=="推行接驳"
    assert [item["name"] for item in legs[1]["plan"]["stops"]]==["骑行起点","骑行终点"]


def test_steps_walk_then_pick_up_never_push():
    root,hits=corridor(mountain="steps")
    legs=check(root,hits)
    assert [s["mode"] for s in legs]==["walking","bicycling","walking"]
    assert legs[0]["connection"]=="步行接驳"
    assert [p["osm_way"] for p in legs[1]["plan"]["waypoints"]]==[0,12]


def test_slow_mixed_candidate_is_pure_walk():
    root,hits=corridor(bike_m=81)
    legs=check(root,hits)
    assert len(legs)==1 and legs[0]["mode"]=="walking"
    assert legs[0]["connection"]=="全程步行建议"


def test_direct_cycle_not_replaced():
    root,hits=corridor()
    for way in root.findall("way"):
        way.find("tag").set("v","residential")
    legs=check(root,hits)
    assert len(legs)==1 and legs[0]["mode"]=="bicycling"
    assert "connection" not in legs[0]


def test_no_invented_path_when_end_private():
    root,hits=corridor()
    ET.SubElement(root.find("way[@id='13']"),"tag",k="foot",v="private")
    with pytest.raises(ValueError,match="找不到能连通|离可通行路网太远"):
        check(root,hits)


def test_worker_reports_each_stage_with_exact_replay_distance(monkeypatch,tmp_path):
    root,hits=corridor()
    for name,(_,_,ident,_,_) in hits:
        ET.SubElement(root.find(f"node[@id='{ident}']"),"tag",k="name",v=name)
        ET.SubElement(root.find(f"node[@id='{ident}']"),"tag",k="tourism",v="viewpoint")
    cache=tmp_path/"data.osm"
    cache.write_text(ET.tostring(root,encoding="unicode"),encoding="utf-8")
    monkeypatch.setattr(launcher_worker,"_map_file",lambda request:cache)
    stops=[dict(name=name,kind="node",osm=str(i),mode_to_next="bicycling") for name,(_,_,i,_,_) in hits]
    r=launcher_worker._bike_plan(dict(city="验收地区",input="从山顶骑车到广场。",stops=stops))
    expected=check(root,hits)
    assert [s["meters"] for s in r["stages"]]==[s["meters"] for s in expected]
    assert [s["mode"] for s in r["stages"]]==["walking","bicycling","walking"]
