import xml.etree.ElementTree as ET
import pytest
from baker.multimodal import annotate,extract_services,transit_leg,road_graph,road_path,plan_legs

def hit(n,x,y,cat='user_pin'):
    return (n,(1,'node',1,(x,y),cat))

def test_annotate_station_suffix_and_per_leg_default():
    stops=[dict(name='甲站',category='bus_stop'),dict(name='乙站',category='bus_stop'),dict(name='商场')]
    assert [s.get('mode_to_next') for s in annotate('从甲站公交站坐公交到乙站公交站，再骑车到商场。',stops)]==['bus','bicycling',None]
    stops=[dict(name='甲站'),dict(name='乙站')]
    assert annotate('从甲站先坐地铁后骑车到乙站',stops)[0]['mode_to_next']=='choose'
    assert annotate('从甲站不坐公交到乙站',stops)[0]['mode_to_next']=='choose'

ROAD=ET.fromstring("""<osm>
<node id="1" lat="35.4" lon="116.60"/><node id="2" lat="35.4" lon="116.603"/>
<node id="3" lat="35.403" lon="116.603"/><node id="4" lat="35.403" lon="116.60"/>
<way id="10"><nd ref="1"/><nd ref="2"/><tag k="highway" v="residential"/><tag k="oneway" v="yes"/><tag k="oneway:bicycle" v="no"/></way>
<way id="11"><nd ref="2"/><nd ref="3"/><nd ref="4"/><nd ref="1"/><tag k="highway" v="residential"/></way>
<way id="12"><nd ref="1"/><nd ref="3"/><tag k="highway" v="footway"/></way>
<way id="13"><nd ref="2"/><nd ref="4"/><tag k="highway" v="residential"/><tag k="motor_vehicle" v="no"/></way>
</osm>""")
def test_driving_and_bike_graph_oneway_access_and_no_footway():
    a,b=hit("起点",116.603,35.4),hit("终点",116.60,35.4)
    modes={m:road_graph(ROAD,m) for m in ('driving','bicycling')}
    assert [n for n,_,_ in road_path(modes['driving'],'driving',a,b)[1]]==[2,3,4,1]
    assert [n for n,_,_ in road_path(modes['bicycling'],'bicycling',a,b)[1]]==[2,1]
    assert all(e[-1]!=12 for graph in modes.values() for edges in graph[1].values() for e in edges)
    assert all(e[-1]!=13 for edges in modes['driving'][1].values() for e in edges)
    assert any(e[-1]==13 for edges in modes['bicycling'][1].values() for e in edges)

def test_public_transit_requires_direction_complete_station_sequence():
    a,b=hit('中山路',116.60,35.4,'bus_stop'),hit('大学站',116.61,35.4,'bus_stop')
    rows=[dict(id='1',ref='5',name='',mode='bus',stops=[[['中山路'],116.60,35.4,'platform'],[['大学'],116.61,35.4,'platform']])]
    assert transit_leg(rows,'bus',a,b)['line']=='5'
    with pytest.raises(ValueError,match='完整线路'):transit_leg(rows,'bus',b,a)
    with pytest.raises(ValueError,match='完整线路'):transit_leg(rows,'subway',a,b)
    rows[0]['stops'].insert(1,None)
    with pytest.raises(ValueError,match='完整线路'):transit_leg(rows,'bus',a,b)
    with pytest.raises(ValueError,match='不是地图上确认的车站'):transit_leg(rows,'bus',hit('中山路',116.6,35.4),b)

def test_unknown_transport_cannot_fall_back_to_walking():
    with pytest.raises(ValueError,match='选好每段'):plan_legs(ROAD,'',[hit('起点',116.60,35.4),hit('终点',116.603,35.4)],['choose'])

CONNECTOR=ET.fromstring("""<osm>
<node id="1" lat="35.4" lon="116.6000"/><node id="2" lat="35.4" lon="116.6030"/>
<node id="3" lat="35.4" lon="116.60345"/><node id="4" lat="35.4" lon="116.6038"/>
<node id="5" lat="35.4001" lon="116.6038"/><node id="6" lat="35.4002" lon="116.6000"/>
<way id="10"><nd ref="1"/><nd ref="2"/><tag k="highway" v="residential"/></way>
<way id="11"><nd ref="2"/><nd ref="3"/><nd ref="4"/><tag k="highway" v="footway"/><tag k="bicycle" v="dismount"/></way>
<way id="12"><nd ref="4"/><nd ref="5"/><tag k="highway" v="service"/></way>
<way id="13"><nd ref="6"/><nd ref="1"/><tag k="highway" v="footway"/><tag k="bicycle" v="dismount"/></way>
</osm>""")

def test_replan_road_snap_and_verified_short_transfers_dont_jump():
    a=hit("入口",116.6,35.4); b=hit("目的地",116.6038,35.4)
    car=road_graph(CONNECTOR,"driving")
    assert [n for n,_,_ in road_path(car,"driving",a,b)[1]]==[1,2]
    a=("入口",(1,"node",6,(116.6,35.4002),"attraction")); b=("目的地",(1,"node",4,(116.6038,35.4),"attraction"))
    for mode, expected in (("driving","步行接驳"),("bicycling","推行接驳")):
        legs=plan_legs(CONNECTOR,"",[a,b],[mode])
        assert [leg["mode"] for leg in legs]==["walking",mode,"walking"]
        assert [x["connection"] for x in legs if "connection" in x]==[expected,expected]
        assert [[p["osm_node"] for p in leg["plan"]["waypoints"]] for leg in legs]==[[6,1],[1,2],[2,3,4]]
        assert [p["osm_way"] for p in legs[-1]["plan"]["waypoints"]]==[0,11,11]
        assert legs[-1]["end"]=="目的地"
        from baker.multimodal import _staged_events
        stages=_staged_events(legs,[a,b],[{"stop_index":1,"seconds":20}])
        assert ["events" in row for row in stages]==[False,False,True]

def test_replan_does_not_make_up_forbidden_pedestrian_connection():
    fixture=ET.fromstring(ET.tostring(CONNECTOR))
    ET.SubElement(fixture.find("way[@id='11']"),"tag",k="foot",v="private")
    a=hit("入口",116.6,35.4); b=("目的地",(1,"node",4,(116.6038,35.4),"attraction"))
    with pytest.raises(ValueError,match="可用的短途接驳"):
        plan_legs(fixture,"",[a,b],["driving"])

def test_replan_respects_one_way_foot_connection():
    fixture=ET.fromstring(ET.tostring(CONNECTOR))
    ET.SubElement(fixture.find("way[@id='11']"),"tag",k="oneway:foot",v="-1")
    a=hit("入口",116.6,35.4); b=("目的地",(1,"node",4,(116.6038,35.4),"attraction"))
    with pytest.raises(ValueError,match="可用的短途接驳"):
        plan_legs(fixture,"",[a,b],["driving"])


def test_ride_does_not_use_dismount_only_or_conditional_vehicle_streets():
    fixture=ET.fromstring(ET.tostring(ROAD))
    ET.SubElement(fixture.find("way[@id='10']"),"tag",k="bicycle",v="dismount")
    ET.SubElement(fixture.find("way[@id='11']"),"tag",k="motor_vehicle:conditional",v="no @ (Mo-Fr 08:00-17:00)")
    assert all(e[-1]!=10 for edges in road_graph(fixture,"bicycling")[1].values() for e in edges)
    assert all(e[-1]!=11 for edges in road_graph(fixture,"driving")[1].values() for e in edges)


def test_replan_does_not_follow_download_dependencies_outside_map():
    a=hit("入口",116.6,35.4); b=("目的地",(1,"node",4,(116.6038,35.4),"attraction"))
    with pytest.raises(ValueError,match="附近没有可连接的道路"):
        plan_legs(CONNECTOR,"",[a,("目的地",(1,"road",12,(116.6038,35.4),"road"))],["driving"],
                  bounds=[116.599,35.399,116.6035,35.4001])
    legs=plan_legs(CONNECTOR,"",[a,b],["driving"],bounds=[116.599,35.399,116.604,35.4001])
    assert all(35.399<=p["lat"]<=35.4001 for l in legs for p in l["plan"]["waypoints"])


def test_replan_does_not_push_a_bicycle_through_a_stile():
    fixture=ET.fromstring(ET.tostring(CONNECTOR))
    ET.SubElement(fixture.find("node[@id='3']"),"tag",k="barrier",v="stile")
    a=hit("入口",116.6,35.4); b=("目的地",(1,"node",4,(116.6038,35.4),"attraction"))
    legs=plan_legs(fixture,"",[a,b],["bicycling"])
    assert legs[-1]["connection"] in {"步行接驳","全程步行建议"}
    assert not any(p["osm_node"]==3 for row in legs if row["mode"]=="bicycling" or row.get("connection")=="推行接驳"
                   for p in row["plan"]["waypoints"])
