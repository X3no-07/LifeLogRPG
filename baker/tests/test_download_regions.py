import gzip
import socket
import pytest
from baker.download_regions import bbox_at, install, validate_snapshot
from baker.regional_map import map_file

SIMPLE=b'''<osm version="0.6"><node id="1" lat="34.26" lon="108.94" user="person"/>
<node id="2" lat="34.2601" lon="108.9401"><tag k="name" v="Example"/></node>
<way id="3"><nd ref="1"/><nd ref="2"/><tag k="highway" v="footway"/></way></osm>'''

def empty_overture(_xml, bounds):
    return {"version":1,"release":"2026-11-18.0","bbox":list(bounds),"additions":[],"height_updates":{},
            "stats":{"candidate_footprints":0,"new_footprints":0,"with_height_or_floors":0}}


def test_on_demand_registration_reuse_and_privacy(tmp_path):
    base=dict(area_name="钟楼一带",lon=108.94,lat=34.26,radius=.8,region_cache=str(tmp_path))
    hits=[]
    def one(bounds):
        hits.append(bounds)
        return SIMPLE
    saved=install(base,lambda _s:None,one,overture_fetch=empty_overture)
    reused=install(base,lambda _s:None,one,overture_fetch=lambda *_:pytest.fail("cached sidecar reused"))
    assert len(hits)==1 and not saved["cached"] and reused["cached"]
    fn=map_file(tmp_path,"钟楼一带",tmp_path)
    assert fn.is_file() and b"user=" not in gzip.decompress(fn.read_bytes())
    assert saved["entry"]["stats"]["roads"]==1
    assert saved["overture_release"] == reused["overture_release"] == "2026-11-18.0"
    assert saved["overture_buildings"] == 0

def test_invalid_request_and_provider_failure_not_installed(tmp_path):
    with pytest.raises(ValueError):bbox_at(108,35,40)
    with pytest.raises(ValueError):validate_snapshot(b"<osm><remark>error</remark></osm>",[108,34,109,35])
    with pytest.raises(ValueError):
        install(dict(area_name="失效地图",lon=108,lat=35,radius=1,region_cache=str(tmp_path)),
                lambda _s:None,lambda _b:b"<html>unavailable</html>")
    assert not (tmp_path/"regions.json").exists()


def test_primary_failure_switches_to_backup_once(monkeypatch):
    import io
    import urllib.error
    from baker import download_regions as downloads

    requests, stages = [], []
    def opened(request, timeout):
        requests.append(request.full_url)
        if len(requests) == 1:
            raise urllib.error.URLError("offline")
        return io.BytesIO(SIMPLE)

    monkeypatch.setattr(downloads.urllib.request, "urlopen", opened)
    result = downloads.fetch_osm(downloads.bbox_at(102.702278, 25.050419, 1), stages.append)
    assert result == SIMPLE
    assert len(requests) == 2 and stages == ["download_backup"]
    assert [url.split("?")[0] for url in requests] == list(downloads.APIS)
    assert requests[0].split("?")[1] == requests[1].split("?")[1]


def test_both_providers_fail_without_writing_cache(tmp_path, monkeypatch):
    import urllib.error
    from baker import download_regions as downloads

    def opened(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 502, "busy", None, None)

    monkeypatch.setattr(downloads.urllib.request, "urlopen", opened)
    with pytest.raises(ValueError, match="两个地图源.*HTTP 502 / HTTP 502"):
        install(dict(area_name="昆明翠湖", lon=102.702278, lat=25.050419,
                     radius=1, region_cache=str(tmp_path)), lambda _s: None)
    assert not (tmp_path / "regions.json").exists()


def test_shipped_tinyworlds_opt_in_does_not_replace_existing_atlases(tmp_path):
    import json
    from baker.regional_map import tinyworlds_region

    (tmp_path / "regions").mkdir()
    (tmp_path / "regions" / "kunming-green-lake.osm.gz").write_bytes(gzip.compress(SIMPLE))
    regions = [{"city": "昆明翠湖", "id":"kunming-green-lake", "renderer":"tinyworlds"},
               {"city": "西安", "id":"xian-bell"}]
    (tmp_path / "regions.json").write_text(json.dumps({"regions":regions}))
    assert tinyworlds_region(tmp_path, "昆明翠湖")["map_path"].endswith("kunming-green-lake.osm.gz")
    assert tinyworlds_region(tmp_path, "西安") is None


@pytest.mark.parametrize("direct_ok", [True, False])
def test_clean_small_pack_direct_osm_then_backup(tmp_path, monkeypatch, direct_ok):
    import io
    from baker import download_regions as dl

    calls, stages = [], []
    def opened(request, timeout):
        url=request.full_url
        calls.append(url)
        if len(calls)==1 and not direct_ok:
            return io.BytesIO(b"<html>Busy</html>")
        return io.BytesIO(SIMPLE)

    monkeypatch.setattr(dl.urllib.request, "urlopen", opened)
    req=dict(area_name="自选测试区域",lon=108.94,lat=34.26,radius=1,region_cache=str(tmp_path),prefer_direct_osm=True)
    result=install(req,stages.append,terrain_fetch=lambda _: {"version":1,"profile":"regional-art","surfaces":[]},overture_fetch=empty_overture)
    assert calls[0].startswith("https://api.openstreetmap.org/api/0.6/map?bbox=")
    assert len(calls)==(1 if direct_ok else 2)
    assert ("download_backup" in stages)==(not direct_ok)
    if not direct_ok:
        assert calls[1].startswith(dl.APIS[0])
    assert result["entry"]["source"]==("OpenStreetMap API / ODbL" if direct_ok else "OpenStreetMap / Overpass")


def test_required_overture_failure_preserves_existing_pack(tmp_path):
    import json
    from baker.overture_region import sidecar

    req=dict(area_name="校区一带",lon=108.94,lat=34.26,radius=.8,region_cache=str(tmp_path))
    stages=[]
    def failed(*_):
        raise ValueError("Overture 下载失败")
    with pytest.raises(ValueError,match="Overture 下载失败"):
        install(req,stages.append,lambda _:SIMPLE,overture_fetch=failed)
    assert stages[-1]=="download_overture"
    assert not (tmp_path/"regions.json").exists()
    assert not list((tmp_path/"regions").iterdir())

    initial=install(req,stages.append,lambda _:SIMPLE,overture_fetch=empty_overture)
    fn=map_file(tmp_path,"校区一带",tmp_path)
    catalog=tmp_path/"regions.json"
    state=fn.read_bytes(),catalog.read_bytes()
    sidecar(fn).write_bytes(b"broken gzip")
    with pytest.raises(ValueError,match="Overture 下载失败"):
        install(req,stages.append,lambda _:pytest.fail("legacy map should be kept"),overture_fetch=failed)
    assert (fn.read_bytes(),catalog.read_bytes())==state
    upgraded=install(req,stages.append,lambda _:pytest.fail("legacy map should be kept"),overture_fetch=empty_overture)
    assert upgraded["cached"] and upgraded["overture_buildings"]==0 and upgraded["entry"]==initial["entry"]
