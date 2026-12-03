import xml.etree.ElementTree as ET
import pytest
from baker.route_review import PlaceIndex
from baker.zero_key import plan_diary

MAP=ET.fromstring('''<osm>
 <node id="1" lon="121.40" lat="31.20"><tag k="name" v="起点公园"/><tag k="leisure" v="park"/></node>
 <node id="2" lon="121.401" lat="31.20"/>
 <node id="3" lon="121.402" lat="31.201"/>
 <node id="4" lon="121.403" lat="31.20"><tag k="name" v="终点广场"/><tag k="place" v="square"/></node>
 <node id="5" lon="121.403" lat="31.201"/>
 <way id="10"><nd ref="1"/><nd ref="2"/><nd ref="4"/><tag k="highway" v="footway"/></way>
 <way id="11"><nd ref="2"/><nd ref="3"/><tag k="highway" v="pedestrian"/><tag k="name" v="步行巷子"/></way>
 <way id="12"><nd ref="3"/><nd ref="5"/><nd ref="4"/><tag k="highway" v="footway"/></way>
 <way id="13"><nd ref="1"/><nd ref="5"/><tag k="highway" v="footway"/><tag k="name" v="封闭道路"/><tag k="access" v="private"/></way>
 </osm>''')

def test_review_never_silently_turns_road_phrase_into_route():
    d="先去起点公园，再沿步行巷子走到终点广场"
    idx=PlaceIndex(root=MAP)
    preview=idx.preview(d)
    assert preview["road_hint"]
    assert [x["name"] for x in preview["stops"]]==["起点公园","终点广场"]
    plain=plan_diary(d,MAP,matched=idx.select(preview["stops"]))
    assert [n["osm_node"] for n in plain["waypoints"]]==[1,2,4]
    road=idx.search("步行巷子")[0]
    assert road["kind"]=="road"
    selected=[preview["stops"][-1],road,preview["stops"][0]]
    verified=idx.select(selected)
    routed=plan_diary(d,MAP,matched=verified)
    assert [s["name"] for s in routed["stops"]]==["终点广场","步行巷子","起点公园"]
    assert routed["stops"][1]["route_node"]==3
    assert [n["osm_node"] for n in routed["waypoints"]]==[4,5,3,2,1]

def test_review_requires_valid_local_map_id_and_respects_access():
    idx=PlaceIndex(root=MAP)
    a,b=idx.preview("起点公园、终点广场")["stops"]
    assert not idx.search("封闭道路")
    with pytest.raises(ValueError,match="找不到"):
        idx.select([dict(a,osm="99"),b])
    with pytest.raises(ValueError,match="重复"):
        idx.select([a,a])
    with pytest.raises(ValueError,match="2 到 10"):
        idx.select([a])

def test_ambiguous_landmark_is_omitted_not_randomly_used():
    extra=ET.fromstring('<node id="99" lon="121.47" lat="31.27"><tag k="name" v="起点公园"/><tag k="leisure" v="park"/></node>')
    other=ET.fromstring(ET.tostring(MAP))
    other.append(extra)
    idx=PlaceIndex(root=other)
    result=idx.preview("起点公园，再到终点广场")
    assert result["ambiguous"]==["起点公园"]
    assert [s["name"] for s in result["stops"]]==["终点广场"]
    assert len(idx.search("起点公园"))==2


def test_named_places_cover_commerce_residence_and_bus_independently():
    root=ET.fromstring('''<osm>
    <node id="1" lon="116.60" lat="35.40"><tag k="name" v="齐鑫花园"/><tag k="highway" v="bus_stop"/></node>
    <node id="2" lon="116.6001" lat="35.4001"><tag k="name" v="齐鑫花园"/><tag k="building" v="residential"/></node>
    <node id="3" lon="116.59" lat="35.42"><tag k="name" v="济宁太白路万达广场"/><tag k="building" v="commercial"/></node>
    <node id="4" lon="116.59" lat="35.415"><tag k="name" v="济宁东万达广场"/><tag k="shop" v="mall"/></node>
    </osm>''')
    idx=PlaceIndex(root=root)
    home=idx.search("齐鑫花园")
    assert {c["category"] for c in home}=={"bus_stop","residential"}
    assert [x["category"] for x in idx.preview("从齐鑫花园到济宁太白路万达广场")["stops"]]==["residential","commercial"]
    assert [x["category"] for x in idx.preview("齐鑫花园公交站")["stops"]]==["bus_stop"]
    bus_only=ET.fromstring(ET.tostring(root)); bus_only.remove(bus_only.find("node[@id='2']"))
    assert PlaceIndex(root=bus_only).preview("齐鑫花园小区")["stops"]==[]
    p=idx.preview("山东省济宁市任城区齐新花园小区到离这最近的万达广场。")
    assert p["stops"]==[] and p["nearest_query"]=="万达广场"
    assert {x["category"] for x in p["suggested"]}=={"commercial","shopping"}
    assert idx.preview("最近去了济宁太白路万达广场")["nearest_query"]==""


def test_saved_pin_prefers_residential_name_without_mistaking_transit():
    root=ET.fromstring("""<osm>
    <node id="1" lon="116.60" lat="35.40"><tag k="name" v="齐鑫花园"/><tag k="highway" v="bus_stop"/></node>
    <node id="2" lon="116.601" lat="35.40"/>
    <node id="3" lon="116.602" lat="35.40"><tag k="name" v="万达广场"/><tag k="shop" v="mall"/></node>
    <way id="9"><nd ref="1"/><nd ref="2"/><nd ref="3"/><tag k="highway" v="footway"/></way>
    </osm>""")
    idx=PlaceIndex(root=root)
    idx.add_pins([{"name":"齐鑫花园","osm":"12345","lon":116.601,"lat":35.40}])
    review=idx.preview("从齐鑫花园小区到万达广场")
    assert [s["kind"] for s in review["stops"]]==["pin","node"]
    assert {c["category"] for c in idx.search("齐鑫花园")}=={"bus_stop","user_pin"}
    plan=plan_diary("",root,matched=idx.select(review["stops"]))
    assert plan["stops"][0]["route_node"]==2
    other=PlaceIndex(root=root)
    other.add_pins([{"name":"远离道路","osm":"56789","lon":116.601,"lat":35.41}])
    with pytest.raises(ValueError,match="离最近可步行道路"):
        plan_diary("",root,matched=other.select(other.preview("从远离道路到万达广场")["stops"]))
