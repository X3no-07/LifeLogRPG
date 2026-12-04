import gzip
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from baker.elevation import SOURCE, install, load, make_grid, sample, sidecar


BOX=(120.350,36.055,120.375,36.080)


def flat_png(*_):
    return Image.new("RGB",(256,256),(128,42,0))


def regional(heights):
    return {"version":1,"source":SOURCE,"bbox":list(BOX),"cols":2,"rows":2,"meters":heights}


def test_terrarium_decodes_metres_and_only_intersecting_tiles():
    calls=[]
    def fetched(x,y):
        calls.append((x,y))
        return flat_png()
    g=make_grid(BOX,fetched)
    assert set(g["meters"])=={42}
    assert 1<=len(calls)<=4 and len(set(calls))==len(calls)
    assert g["bbox"]==list(BOX) and g["cols"]>60 and g["rows"]>60


def test_same_region_cache_reused_without_network(tmp_path):
    p=tmp_path/"map.osm.gz"
    install(p,BOX,lambda _:None,flat_png)
    events=[]
    def wrong(*_):
        pytest.fail("same range must be reused offline")
    assert install(p,BOX,events.append,wrong)=={"elevation_status":"ready"}
    assert not events
    assert load(p,(120,36,121,37)) is None


def test_source_failure_does_not_invent_height_or_fail_map(tmp_path):
    p=tmp_path/"map.osm.gz"
    p.write_bytes(b"installed map")
    def fail(*_):
        raise OSError("offline")
    assert install(p,BOX,lambda _:None,fail)=={"elevation_status":"unavailable"}
    assert load(p,BOX) is None and p.read_bytes()==b"installed map"


def test_bilinear_from_northwest_and_no_invented_outside_slope():
    g=regional([100,0,0,0])
    assert sample(g,BOX[0],BOX[3])==100
    assert abs(sample(g,(BOX[0]+BOX[2])/2,(BOX[1]+BOX[3])/2)-25)<1e-8
    assert sample(g,BOX[2]+.01,BOX[1])==0


def test_malformed_or_wrong_version_grid_is_ignored(tmp_path):
    p=tmp_path/"map.osm.gz"
    g=regional([1,2,3,4])
    g["meters"][-1]=float("nan")
    sidecar(p).write_bytes(gzip.compress(json.dumps(g).encode()))
    assert load(p,BOX) is None


@pytest.mark.skipif(not shutil.which("node"),reason="Node required for Tinyworlds")
def test_ocean_stays_flat_in_same_sampler_even_with_inaccurate_coastal_dem():
    root=Path(__file__).resolve().parents[2]
    script="""
      import {makeGeo,makeProjection} from './runtime_tinyworlds/upstream/projection.js';
      import {makeRelief} from './runtime_tinyworlds/relief.mjs';
      const bounds=[120,36,120.02,36.02];
      const p=makeProjection(makeGeo(120.01,36.01,0,.5));
      const terrain=makeRelief({bbox:bounds,cols:2,rows:2,meters:[120,90,10,8]}, p,
        [{nodes:[[120,36],[120.01,36],[120.01,36.02],[120,36.02],[120,36]],holes:[]}]);
      if(terrain.point(120.005,36.015)!==0||terrain.point(120.007,36.004)!==0||
         terrain.point(120.018,36.015)<60||terrain.datum!==0)process.exit(1);
    """
    subprocess.run(["node","--input-type=module","-e",script],cwd=root,check=True,timeout=10)


def test_single_retry_uses_same_public_tiles_on_regional_aws_endpoint(monkeypatch):
    import io
    from baker.elevation import _fetch
    image=io.BytesIO()
    flat_png().save(image,format="PNG")
    urls=[]
    def exchange(req,timeout):
        urls.append(req.full_url)
        assert timeout==7
        if len(urls)==1:
            raise TimeoutError("temporary")
        return io.BytesIO(image.getvalue())
    monkeypatch.setattr("urllib.request.urlopen",exchange)
    assert _fetch(3417,1607).size==(256,256)
    assert urls==[
        "https://elevation-tiles-prod.s3.amazonaws.com/terrarium/12/3417/1607.png",
        "https://s3.us-east-1.amazonaws.com/elevation-tiles-prod/terrarium/12/3417/1607.png",
    ]
