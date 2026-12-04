import gzip
import json
from baker.download_regions import install
from baker.regional_surfaces import mapped_surfaces
from baker.worldcover import STEP, _rectangles

XML=b'<osm><node id="1" lon="118.78" lat="32.02"/><node id="2" lon="118.781" lat="32.02"/><node id="3" lon="118.781" lat="32.021"/><way id="1"><nd ref="1"/><nd ref="2"/><tag k="highway" v="footway"/></way><way id="2"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="1"/><tag k="leisure" v="pitch"/><tag k="sport" v="basketball"/></way><way id="3"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="1"/><tag k="amenity" v="school"/></way></osm>'


def test_surface_requires_mapped_geometry_and_vendor_tree_disclosure():
    assert [p["kind"] for p in mapped_surfaces(XML)] == ["court","campus"]
    cells=[bytes([10,10,50,90]),bytes([10,10,50,50]),bytes([30,30,50,50])]
    p=_rectangles(118.,32.,cells,(118.,32.-3*STEP,118.+4*STEP,32.))
    assert [f["kind"] for f in p] == ["forest","meadow"]
    assert p[0]["nodes"][0][1] == 32-2*STEP


def test_worldcover_is_optional_and_updates_without_refetching_osm(tmp_path):
    request=dict(area_name="测试新区",lon=118.78,lat=32.02,radius=.7,region_cache=str(tmp_path))
    stages=[]
    def unavailable(_bbox):
        raise OSError("offline")
    from baker.overture_region import build_layer
    first=install(request,stages.append,lambda _:XML,unavailable,
                  overture_fetch=lambda xml,bounds:build_layer(xml,bounds,"2026-11-18.0",[]))
    assert first["landcover"]=="osm" and not first["cached"]
    assert stages[-1]=="download_landcover"
    def overpass_should_not_be_called(_): raise AssertionError("OSM already cached")
    def territory(_):
        return {"version":1,"profile":"regional-art","surfaces":[]}
    again=install(request,stages.append,overpass_should_not_be_called,territory)
    third=install(request,stages.append,overpass_should_not_be_called,overpass_should_not_be_called)
    assert [again["landcover"],third["landcover"]]==["worldcover","worldcover"]
    assert again["cached"] and third["cached"]
    path=next((tmp_path/"regions").glob("*.scene-surfaces.json.gz"))
    assert json.loads(gzip.decompress(path.read_bytes()))==territory(None)
