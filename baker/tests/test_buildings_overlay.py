import gzip,json
from baker.buildings_overlay import augment,footprint_key

NODES=[[116.601,35.401],[116.602,35.401],[116.602,35.402],[116.601,35.401]]

def test_offline_buildings_augment_keeps_roads_and_base_map_unmodified(tmp_path):
    road=[{"nodes":NODES}]
    osm=dict(buildings=[{"nodes":NODES,"levels":1}],roads=road)
    layer={"version":1,"release":"test","additions":[{"id":"extra","nodes":NODES,"levels":None,"height_m":None}],
           "height_updates":{footprint_key(NODES):{"height_m":6.4,"levels":2}}}
    (tmp_path/"jining-overture-buildings.json.gz").write_bytes(gzip.compress(json.dumps(layer).encode()))
    enriched,release=augment(osm,"济宁",tmp_path)
    assert release=="test" and enriched["roads"] is road
    assert osm["buildings"]==[{"nodes":NODES,"levels":1}]
    assert enriched["buildings"][0]["height_m"]==6.4 and enriched["buildings"][1]["levels"]==1
    assert augment(osm,"上海",tmp_path)==(osm,"")

def test_absent_or_corrupt_file_uses_original_map(tmp_path):
    osm={"buildings":[]}
    assert augment(osm,"济宁",tmp_path)==(osm,"")
    (tmp_path/"jining-overture-buildings.json.gz").write_bytes(b"not a gzip")
    assert augment(osm,"济宁",tmp_path)==(osm,"")


def test_regional_sidecar_is_only_used_for_its_own_map(tmp_path):
    data = dict(buildings=[], roads=[])
    layer = {"version":1,"release":"release","additions":[{"nodes":NODES,"source":"Overture",
            "height_m":14,"height_source":"CNBH-10m"}],"height_updates":{}}
    f = tmp_path / "abc.overture-buildings.json.gz"
    f.write_bytes(gzip.compress(json.dumps(layer).encode()))
    layer_data, rel = augment(data,"片区 A",tmp_path,map_path=tmp_path/"abc.osm.gz")
    assert rel=="release" and layer_data["roads"] is data["roads"]
    assert layer_data["buildings"][0]["height_m"]==14
    assert not layer_data["buildings"][0]["floors_known"]
    assert augment(data,"片区 B",tmp_path,map_path=tmp_path/"xyz.osm.gz")==(data,"")


def test_regional_tinyworlds_does_not_replace_osm_floors_with_height_estimate():
    from baker.desktop_tinyworlds import local_features
    osm = {"buildings":[
        {"nodes":NODES,"height_m":9,"tags":{"building:levels":"3"}},
        {"nodes":NODES,"height_m":14,"source":"Overture","floors_known":False,"levels":1},
        {"nodes":NODES,"source":"Overture","floors_known":True,"levels":4},
    ]}
    features=local_features(osm)["buildings"]
    assert [(b["height"],b["floors"]) for b in features] == [(None,3),(14,None),(None,4)]
