import pytest

from baker.multimodal import _stage_times
from baker.transit_timing import schedule


def stage(mode):
    return {"mode": mode, "kind": "map" if mode == "walking" else "transit",
            "timing_distance": 900, "start": "甲", "end": "乙"}


def stops():
    return [("甲", (1,"node",101,(120.3,36.0),"transport_station")),
            ("乙", (1,"node",102,(120.31,36.02),"transport_station"))]


def test_bus_inside_map_one_second():
    legs,d,t=schedule([stage("walking"),stage("bus"),stage("walking")],stops(),30,[],_stage_times)
    assert t == pytest.approx([14.5,1.,14.5]) and sum(t)==pytest.approx(d)


def test_subway_only_load_has_same_area_real_endpoint_coordinates():
    legs,d,t=schedule([stage("subway")],stops(),30,[],_stage_times)
    assert [x["kind"] for x in legs] == ["map","transit","map"]
    assert legs[0]["plan"]["waypoints"][0]["osm_node"]==101
    assert legs[2]["plan"]["waypoints"][0]["osm_node"]==102
    assert t == pytest.approx([2.,1.,2.]) and d==5


def test_many_transfers_keep_map_time_and_do_not_falsify_animation_length():
    flow=[stage("walking"),*[stage("subway") for _ in range(3)],*[stage("bus") for _ in range(4)],stage("walking")]
    _,d,t=schedule(flow,stops(),5,[],_stage_times)
    assert t[1:-1]==[1.]*7 and d==8
    assert t[0]==pytest.approx(.5) and t[-1]==pytest.approx(.5)


def test_unchanged_train_keeps_original_timing():
    flow=[stage("walking"),stage("train")]
    _,d,t=schedule(flow,stops(),30,[],_stage_times)
    assert d==30 and t==_stage_times(flow,30,[])


def test_diary_event_not_allocated_to_curtain():
    local=stage("walking")
    local["events"]=[{"seconds":8.,"kind":"stay"}]
    _,d,t=schedule([local,stage("bus")],stops(),12,local["events"],_stage_times)
    assert t==pytest.approx([11.,1.]) and d==12
    assert 0<local["events"][0]["play_seconds"]<11
