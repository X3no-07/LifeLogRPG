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
