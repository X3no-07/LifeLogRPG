"""Build a bounded original-art pack from any verified route in China."""
import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def extent(route,padding_km):
    points=route.get("waypoints",[])
    if not 2<=len(points)<=30000:
        raise ValueError("Need two or more real WGS84 route points")
    xs,ys=zip(*[(float(p["lon"]),float(p["lat"])) for p in points])
    if any(not math.isfinite(a) or not 70<a<140 for a in xs) or any(not math.isfinite(a) or not 15<a<56 for a in ys):
        raise ValueError("Expected WGS84 coordinates within the China regional envelope")
    lat=(min(ys)+max(ys))/2
    dy=padding_km/111.195
    dx=dy/math.cos(math.radians(lat))
    values=(min(xs)-dx,min(ys)-dy,max(xs)+dx,max(ys)+dy)
    if values[2]-values[0]>.12 or values[3]-values[1]>.12:
        raise ValueError("Route too long for one region; split into local stages")
    return dict(zip(("west","south","east","north"),map(lambda n:round(n,5),values)))


def main():
    p=argparse.ArgumentParser()
    p.add_argument("pipeline",type=Path,help="Tinyworlds pipeline directory with compiled LifeLog region adapter")
    p.add_argument("route",type=Path,help="Verified route JSON with WGS84 waypoints")
    p.add_argument("packs",type=Path,help="Destination data/tinyworlds_regions directory")
    p.add_argument("--osm",type=Path,help="Use a local OSM snapshot instead of querying Overture")
    p.add_argument("--jining-overlay",type=Path,help="Optional previously verified Jining supplement directory (Jining only)")
    p.add_argument("--padding-km",type=float,default=1.5)
    a=p.parse_args()
    if not math.isfinite(a.padding_km) or not 1.2<=a.padding_km<=4:
        p.error("padding must be 1.2–4 km")
    if a.jining_overlay and not a.osm:
        p.error("the optional overlay needs a local OSM file")
    bbox=extent(json.loads(a.route.read_text(encoding="utf-8-sig")),a.padding_km)
    mode="local-osm" if a.osm else "public-overture"
    digest=hashlib.sha256(json.dumps([bbox,mode,os.getenv("OVERTURE_RELEASE","2026-10-21.0")],sort_keys=True).encode())
    for local in [a.osm, a.jining_overlay / "jining-overture-buildings.json.gz" if a.jining_overlay else None]:
        if local:
            with local.open("rb") as file:
                digest.update(hashlib.file_digest(file,"sha256").digest())
    ident="lifelog-"+digest.hexdigest()[:16]
    output=a.packs.resolve()/ident
    if (output/"atlas.json").is_file():
        print(output);return
    a.packs.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".tinyworlds-",dir=a.packs) as work:
        d=Path(work).resolve()
        job=d/"job.json"
        job.write_text(json.dumps(dict(id=ident,bbox=bbox)))
        pipe=a.pipeline.resolve()
        env={**os.environ,"TINY_CITY":"lifelog","TINY_VIEW":"grid","LIFELOG_CITY_JOB":str(job)}
        def node(*args):
            subprocess.run(["node",*map(str,args)],cwd=pipe,env=env,check=True)
        src=Path(__file__).resolve().parent
        if a.osm:
            argv=[sys.executable,str(src/"osm_scene_layers.py"),str(a.osm.resolve()),str(job),str(d/"layers.json")]
            if a.jining_overlay: argv+=["--jining-overlay",str(a.jining_overlay.resolve())]
            subprocess.run(argv,env={**os.environ,"PYTHONPATH":str(src.parent.parent)+os.pathsep+os.getenv("PYTHONPATH","")},check=True)
            # These two adapters are copied once into the external pipeline root.
            node("lifelog-local-parquet.mjs",d/"layers.json")
        else:
            node("dist/cli.js","fetch","--only","overture")
        node("dist/cli.js","scene")
        node("lifelog-region-export.mjs",job,a.route.resolve(),d/"pack")
        shutil.move(d/"pack",output)
    print(output)


if __name__=="__main__":
    main()
