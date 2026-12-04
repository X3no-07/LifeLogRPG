import shutil
import subprocess
from pathlib import Path

import pytest

ROOT=Path(__file__).resolve().parents[2]
CASES={
    "flat": "if(visualScale(0)!==1 || visualScale(11)!==1) process.exit(1);",
    "hilly": """const r=terrain([0,90,40,145]);
                 if(r.scale!==1.45||r.height(120.02,36)!==210.25||
                 r.realHeight(120.02,36)!==145) process.exit(1);""",
    "very_tall": """const r=terrain([10,1800,1000,2000]);
                    if(r.height(120.02,36)-r.realHeight(120.02,36)!==75) process.exit(1);""",
    "coast": """const r=terrain([-10,125,2,45],sea);
                if(r.point(120.005,36.011)!==0||r.point(120.017,36.017)<=0||r.datum!==0)
                  process.exit(1);""",
    "same_camera_frame": """const r=terrain([0,100,40,120],[],{visual:false});
                           if(r.scale!==1||r.point(120.02,36)!==120) process.exit(1);""",
    "continuous_foot_positions": """const r=terrain([0,120,30,90]);
                      if(!(r.point(120.011,36.01)>r.point(120.01,36.01)
                           && r.point(120.009,36.01)<r.point(120.01,36.01))) process.exit(1);""",
}
PRELUDE="""
import {makeGeo,makeProjection} from './runtime_tinyworlds/upstream/projection.js';
import {makeRelief,visualScale} from './runtime_tinyworlds/relief.mjs';
const bounds=[120,36,120.02,36.02];
const proj=makeProjection(makeGeo(120.01,36.01,0,.5));
const terrain=(meters,sea=[],opts={})=>makeRelief({cols:2,rows:2,meters,bbox:bounds},proj,sea,opts);
const sea=[{nodes:[[120,36],[120.01,36],[120.01,36.02],[120,36.02],[120,36]],holes:[]}];
"""

@pytest.mark.parametrize("body",CASES.values(),ids=CASES)
@pytest.mark.skipif(not shutil.which("node"),reason="Node required for Tinyworlds")
def test_projected_relief(body):
    subprocess.run(["node","--input-type=module","-e",PRELUDE+body],cwd=ROOT,check=True,timeout=10)


def test_stationary_relief_has_start_and_end_times_for_replay_and_history(tmp_path):
    import json
    from PIL import Image
    from baker.iso_art import _write_map
    pose={"osm_node":42,"lon":120.02,"lat":36.01,"m":0}
    plan={"total_m":0,"waypoints":[pose],"stops":[{"name":"山上","route_node":42,"arrival_m":0}]}
    route=[(pose["lon"],pose["lat"])]
    image=Image.new("RGBA",(20,20))
    file=tmp_path/"iso.json"
    _write_map(plan,{},3.0,"山城",file,route,lambda _: (8.,9.),image,image,"",(),True,terrain={"spread":100})
    data=json.loads(file.read_text(encoding="utf-8"))
    assert data["points"]==[[8.,9.,0.],[8.,9.,3.]]
    assert data["meters"]==0 and data["terrain"]["spread"]==100
