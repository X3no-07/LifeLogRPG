import pytest
from baker.diary_events import events_for_stops, map_timeline, mask_quotes
from baker.multimodal import _staged_events, _stage_times

def test_literal_diary_events_and_negation():
    text='从西门到了图书馆，待了半小时，说：“公交改天再坐。”然后去公园，没停留5分钟。'
    got=events_for_stops(text,['西门','图书馆','公园'])
    assert [(e['stop'],e['kind']) for e in got]==[('图书馆','stay'),('图书馆','speech')]
    assert got[0]['seconds']==1800
    assert got[1]['text']=='公交改天再坐。'
    assert '公交' not in mask_quotes(text)
    assert not events_for_stops('先说：“别等我。”再从西门去图书馆', ['西门','图书馆'])
    assert not events_for_stops('到了公园，看到一块写着“营业中”的牌子。', ['公园'])
    timed=events_for_stops('到了公园待了一会儿，后来在图书馆停留2个小时15分钟。', ['公园','图书馆'])
    assert timed[0]['estimated'] is True and timed[1]['seconds']==8100
    edge=events_for_stops('在图书馆停一个半小时，喊：‘出发。’ 到了车站，坐了30分钟地铁。', ['图书馆','车站'])
    assert [e['kind'] for e in edge]==['stay','speech']
    assert edge[0]['seconds']==5400 and edge[1]['text']=='出发。'

def test_seekable_hold_keeps_position_and_total_including_terminal_dialogue():
    wp=[dict(osm_node=i,m=i*100) for i in range(3)]
    stops=[dict(route_node=i,arrival_m=i*100) for i in range(3)]
    specs=events_for_stops('从西门，到了图书馆停了20分钟，随后到南门说：“回家。”',['西门','图书馆','南门'])
    points,events=map_timeline(wp,stops,specs,17)
    assert [p for p,_ in points]==[0,1,1,2,2]
    assert points[0][1]==0 and points[-1][1]==17
    assert events[0]['t0']==points[1][1] and events[0]['t1']==points[2][1]
    assert events[1]['t0']==points[3][1] and events[1]['t1']==17
    assert all(a[1]<b[1] for a,b in zip(points,points[1:]))
    assert events[1]['text']=='回家。'

def test_transit_to_walk_starts_with_stop_hold_and_uses_own_stage_clock():
    hits=[(n,(1,'node',i,(116.6+i*.01,35.4),'bus_stop')) for i,n in enumerate(('甲站','乙站','丙站'),1)]
    legs=[dict(kind='transit',mode='bus',timing_distance=600),
          dict(kind='map',mode='walking',timing_distance=650)]
    specs=events_for_stops('从甲站坐公交到乙站，停留5分钟，说：“走吧。”再步行到丙站。',[h[0] for h in hits])
    stages=_staged_events(legs,hits,specs)
    assert len(stages)==2 and all(e['stop_index']==0 for e in stages[1]['events'])
    secs=_stage_times(stages,30,specs)
    assert sum(secs)==pytest.approx(30)
    wp=[dict(osm_node=i,m=i*650) for i in range(2)]
    p,e=map_timeline(wp,[dict(route_node=0,arrival_m=0)],stages[1]['events'],secs[1],locked=True)
    assert e[0]['t0']==0 and e[1]['t1']==p[2][1]
    assert [i for i,t in p]==[0,0,0,1]

def test_transit_terminal_still_is_separate_station_stage():
    hits=[(n,(1,'node',i,(116.6+i*.01,35.4),'bus_stop')) for i,n in enumerate(('甲站','乙站'),1)]
    specs=events_for_stops('甲站坐公交到乙站，在那里停留5分钟',['甲站','乙站'])
    stages=_staged_events([dict(kind='transit',mode='bus',timing_distance=500)],hits,specs)
    assert stages[1]['hold'] and stages[1]['plan']['total_m']==0
    d=_stage_times(stages,10,specs)
    a=stages[1]
    p,e=map_timeline(a['plan']['waypoints'],a['plan']['stops'],a['events'],d[1],locked=True)
    assert p[0]==(0,0) and p[-1]==(0,d[1]) and e[-1]['t1']==d[1]


def test_named_dialogue_keeps_npc_name_without_adding_a_speaker_to_self():
    from baker.diary_events import events_for_stops, render_event
    text = '从第二食堂到图书馆。小周说：“先进去吧。”【老张】提醒：“慢一点。”我说：“好。”'
    first, second, third = events_for_stops(text, ["第二食堂", "图书馆"])
    assert first["speaker"] == "小周" and second["speaker"] == "老张"
    assert "speaker" not in third
    assert render_event(first, 2.0, 4.0)["speaker"] == "小周"
    assert render_event(third, 4.0, 6.0)["text"] == "好。"
