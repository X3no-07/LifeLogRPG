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
