import gzip
import socket
import pytest
from baker.download_regions import bbox_at, install, validate_snapshot
from baker.regional_map import map_file

SIMPLE=b'''<osm version="0.6"><node id="1" lat="34.26" lon="108.94" user="person"/>
<node id="2" lat="34.2601" lon="108.9401"><tag k="name" v="Example"/></node>
<way id="3"><nd ref="1"/><nd ref="2"/><tag k="highway" v="footway"/></way></osm>'''

def test_on_demand_registration_reuse_and_privacy(tmp_path):
    base=dict(area_name="钟楼一带",lon=108.94,lat=34.26,radius=.8,region_cache=str(tmp_path))
    hits=[]
    def one(bounds):
        hits.append(bounds)
        return SIMPLE
    saved=install(base,lambda _s:None,one)
    reused=install(base,lambda _s:None,one)
    assert len(hits)==1 and not saved["cached"] and reused["cached"]
    fn=map_file(tmp_path,"钟楼一带",tmp_path)
    assert fn.is_file() and b"user=" not in gzip.decompress(fn.read_bytes())
    assert saved["entry"]["stats"]["roads"]==1

def test_invalid_request_and_provider_failure_not_installed(tmp_path):
    with pytest.raises(ValueError):bbox_at(108,35,40)
    with pytest.raises(ValueError):validate_snapshot(b"<osm><remark>error</remark></osm>",[108,34,109,35])
    with pytest.raises(ValueError):
        install(dict(area_name="失效地图",lon=108,lat=35,radius=1,region_cache=str(tmp_path)),
                lambda _s:None,lambda _b:b"<html>unavailable</html>")
    assert not (tmp_path/"regions.json").exists()
