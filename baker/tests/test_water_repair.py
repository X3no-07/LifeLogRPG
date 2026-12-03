from baker.water_repair import cached_water,complete_water,incomplete_ids
from baker.worldcover import _rectangles


def test_one_incomplete_relation_recovers_and_caches_without_touching_osm(tmp_path):
    raw=b'''<osm><node id="1" lon="1" lat="1"/><node id="2" lon="2" lat="1"/>
    <node id="3" lon="2" lat="2"/><node id="4" lon="1" lat="2"/>
    <way id="1"><nd ref="1"/><nd ref="2"/><nd ref="3"/></way>
    <relation id="44"><member type="way" ref="1" role="outer"/>
    <member type="way" ref="2" role="outer"/><tag k="type" v="multipolygon"/>
    <tag k="natural" v="water"/><tag k="water" v="river"/></relation></osm>'''
    full=raw.replace(b"</osm>",b'<way id="2"><nd ref="3"/><nd ref="4"/><nd ref="1"/></way></osm>')
    assert incomplete_ids(raw)==["44"]
    assert incomplete_ids(full)==[]
    path=tmp_path/"test.osm.gz"
    path.write_bytes(b"original routing unchanged")
    seen=[]
    def fetch(ident):
        seen.append(ident)
        return full
    assert complete_water(path,raw,lambda _:None,fetch)==1
    assert path.read_bytes()==b"original routing unchanged"
    assert cached_water(path)[0]["osm_relation"]=="44"
    assert complete_water(path,raw,lambda _:None,fetch)==1
    assert seen==["44"]


def test_watercover_only_permanent_water_class():
    r=_rectangles(114.0,30.0,[bytes([80,80,50,90])],(113,29,115,31))
    assert [f["kind"] for f in r]==["lake"]
