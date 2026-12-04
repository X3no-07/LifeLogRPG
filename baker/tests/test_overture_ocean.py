import gzip
import json

import pytest

pytest.importorskip("shapely")
pytest.importorskip("duckdb")
from shapely.geometry import Point, Polygon, box, mapping

from baker import overture_ocean as ocean
from baker.desktop_tinyworlds import local_features
from baker.overture_region import HOST, _validated_urls
from baker.water_repair import with_cached_surfaces


BOUNDS=(120.,36.,120.02,36.02)
RELEASE="2026-11-18.0"


def polygon():
    return Polygon(box(119.99,35.99,120.01,36.03).exterior.coords,
                   [box(120.002,36.005,120.004,36.007).exterior.coords])


def test_ocean_clip_keeps_island_and_merges_touching_tiles():
    areas=ocean.clip_shapes([mapping(polygon()),mapping(box(120.01,35.99,120.012,36.03))],BOUNDS)
    assert len(areas)==1 and len(areas[0]["holes"])==1
    p=Polygon(areas[0]["nodes"],areas[0]["holes"])
    assert p.bounds==(120.,36.,120.012,36.02)
    assert p.contains(Point(120.009,36.009))
    assert not p.covers(Point(120.003,36.006))
    assert not p.covers(Point(120.019,36.006))


def test_ocean_cache_shared_inland_and_offline(tmp_path):
    path=tmp_path/"region.osm.gz"
    with gzip.open(tmp_path/"region.water-areas.json.gz","wt") as dest:
        json.dump({"version":1,"areas":[{"osm_relation":"81","nodes":[[120,36],[120.001,36],[120,36.001],[120,36]],"holes":[]}]},dest)
    info=ocean.install(path,BOUNDS,RELEASE,lambda _:None,lambda *_:[polygon().wkb])
    assert info=={"ocean_status":"ready","ocean_areas":1}
    assert ocean.install(path,BOUNDS,RELEASE,lambda _:pytest.fail("network"),lambda *_:pytest.fail("network"))==info
    original={"water":[{"osm_relation":"81","nodes":[]},{"nodes":[[120,36],[120.007,36]],"type":"river"}],"roads":[]}
    joined,ids,sea=with_cached_surfaces(original,path,BOUNDS)
    assert ids=={"81"} and sea and len(joined["water"])==3
    assert len(original["water"])==2
    features=local_features(joined)
    assert len(features["water"])==3 and len(features["water"][-1]["holes"])==1


def test_empty_ocean_check_and_retry_preserves_old(tmp_path):
    path=tmp_path/"region.osm.gz"
    def fail(*_): raise OSError("offline")
    assert ocean.install(path,BOUNDS,RELEASE,lambda _:None,fail)=={"ocean_status":"unavailable","ocean_areas":0}
    assert not ocean.sidecar(path).exists()
    assert ocean.install(path,BOUNDS,RELEASE,lambda _:None,lambda *_:[])=={"ocean_status":"ready","ocean_areas":0}
    assert ocean.load(path,BOUNDS)["areas"]==[]
    assert ocean.install(path,BOUNDS,"2026-12-01.0",lambda _:None,fail)["ocean_status"]=="unavailable"
    assert ocean.load(path,BOUNDS)["release"]==RELEASE
    assert ocean.load(path,(120.01,36.,120.03,36.02)) is None


def test_ocean_urls_limit_to_public_water_parquet():
    url=f"https://{HOST}/release/{RELEASE}/theme=base/type=water/part-1.parquet"
    assert _validated_urls([(url,)],RELEASE,water=True)==[url]
    for bad in [url+"?x=1",url.replace(HOST,"example.com"),url.replace("type=water","type=building")]:
        with pytest.raises(ValueError): _validated_urls([(bad,)],RELEASE,water=True)


def test_mapped_decks_are_render_only():
    xml="""<osm>
      <node id="1" lon="120.0" lat="36.0"/><node id="2" lon="120.01" lat="36.0"/>
      <node id="3" lon="120.01" lat="36.01"/>
      <way id="4"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="1"/>
      <tag k="man_made" v="pier"/></way>
      <way id="5"><nd ref="1"/><nd ref="9"/><tag k="man_made" v="pier"/></way>
    </osm>"""
    f=local_features({"roads":[]},xml)
    assert f["roads"]==[]
    assert f["piers"]==[{"nodes":[(120.,36.),(120.01,36.),(120.01,36.01),(120.,36.)],"area":True}]
