"""Prepare the formal Jining demo using real OSM parcels and ESA WorldCover 2021.

Input cover is a WGS84 GeoJSON polygonization of the clipped WorldCover raster.
The vegetation distribution is classified; individual tree positions are procedural.
"""
import argparse
import gzip
import json
import math
import os
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from shapely import make_valid
from shapely.geometry import Polygon, box, shape
from shapely.ops import transform, unary_union

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from baker.regional_showcase import route_key
from baker.zero_key import plan_diary, tags
from baker.route_review import open_index
from baker.clients.osm import parse_osm_api_xml, parse_overpass
from baker.buildings_overlay import augment
from baker.desktop_tinyworlds import make_frame

DEMO="jining-schools"
LANDUSE={"residential":"housing","commercial":"shopfront","retail":"shopfront",
         "construction":"construction","industrial":"industrial"}
COVER={10:"forest",20:"scrub",30:"meadow",90:"meadow"}
SPORT={"soccer":"pitch","basketball":"court","tennis":"court_green","athletics":"athletics"}


def prepare(data, cover, comparison=None):
    catalog=json.loads((data/"regions.json").read_text(encoding="utf-8"))
    entry=next(x for x in catalog["regions"] if x["id"]==DEMO)
    fmap=data/"regions"/(DEMO+".osm.gz")
    entry={**entry,"map_path":str(fmap)}
    w,s,e,n=entry["bbox"]
    xml=gzip.decompress(fmap.read_bytes()).decode("utf-8")
    root=ET.fromstring(xml)
    nodes={i.get("id"):(float(i.get("lon")),float(i.get("lat"))) for i in root.findall("node")}
    xf=111195*math.cos(math.radians((s+n)/2))
    yf=111195
    to_m=lambda x,y,z=None: ((x-w)*xf,(y-s)*yf)
    to_wgs=lambda x,y,z=None: (x/xf+w,y/yf+s)
    clip=box(0,0,(e-w)*xf,(n-s)*yf)
    records=[]
    def parts(geom):
        if geom.geom_type=="Polygon": yield geom
        elif hasattr(geom,"geoms"):
            for g in geom.geoms: yield from parts(g)
    def append(kind,geom,min_area=32):
        for p in parts(geom.intersection(clip)):
            if p.area<min_area: continue
            p=transform(to_wgs,p.simplify(2.5,preserve_topology=True))
            def ring(r): return [[round(x,7),round(y,7)] for x,y in r.coords]
            records.append({"kind":kind,"nodes":ring(p.exterior),"holes":[ring(r) for r in p.interiors]})
    open_real=[]
    for way in root.findall("way"):
        refs=[p.get("ref") for p in way.findall("nd")]
        if len(refs)<4 or refs[-1]!=refs[0] or any(r not in nodes for r in refs): continue
        t=tags(way)
        kind=LANDUSE.get(t.get("landuse"))
        if t.get("amenity") in {"school","university","hospital"}: kind="campus"
        if t.get("leisure") in {"pitch","track"}:
            kind=SPORT.get(t.get("sport"),"athletics" if t.get("leisure")=="track" else None)
        if not kind: continue
        poly=make_valid(Polygon([to_m(*nodes[r]) for r in refs]))
        append(kind,poly)
        if kind=="athletics":
            # Illustrative infield while respecting the mapped sports footprint.
            infield=poly.buffer(-10.5,join_style="round")
            if infield.area > 300:
                append("athletics_infield",infield)
        if kind in {"pitch","court","court_green","athletics"}: open_real.append(poly)
    # For grass/tree classes, fill tiny one-cell holes and remove isolated classification speckle.
    # OSM courts stay above the satellite vegetation; the window is clipped to the real road-data extent.
    by_kind={}
    for feature in json.loads(cover.read_text())["features"]:
        kind=COVER.get(feature["properties"].get("land_class"))
        if not kind: continue
        g=make_valid(transform(to_m,shape(feature["geometry"])))
        if g.area>=55:
            by_kind.setdefault(kind,[]).append(g)
    obstacle=unary_union(open_real)
    for kind,values in by_kind.items():
        smooth=unary_union(values).buffer(4.3).buffer(-4.0).difference(obstacle)
        append(kind,smooth,90 if kind=="forest" else 130)
    sidecar=fmap.with_name(DEMO+".scene-surfaces.json.gz")
    doc={"version":1,"profile":"jining-showcase","sources":["© OpenStreetMap contributors","ESA WorldCover 2021 v200"],
         "surfaces":records}
    sidecar.write_bytes(gzip.compress(json.dumps(doc,separators=(",",":")).encode(),mtime=0))
    pins=[dict(p,kind="pin",category="user_pin") for p in entry["example_pins"]]
    with open_index(fmap) as index:
        index.add_pins(pins)
        plan=plan_diary(entry["example"],xml,matched=index.select(pins))
    assert plan["total_m"]==1080
    points=[(p["lon"],p["lat"]) for p in plan["waypoints"]]
    osm=parse_overpass(parse_osm_api_xml(xml))
    enriched,_=augment(osm,entry["city"],fmap.parent,map_path=fmap)
    frame,meta=make_frame(points,enriched,entry,return_meta=True,use_prepared=False)
    atlas=fmap.with_name(DEMO+".showcase")
    atlas.mkdir(exist_ok=True)
    frame.ground.save(atlas/"ground.png")
    frame.foreground.save(atlas/"front.png")
    meta.update(route_key=route_key(points), profile="jining-showcase", source="ESA WorldCover 2021 v200 + OSM")
    (atlas/"atlas.json").write_text(json.dumps(meta,separators=(",",":")),encoding="utf-8")
    print("JINING_SHOWCASE",len(records),dict(Counter(x["kind"] for x in records)),sidecar.stat().st_size)
    if comparison:
        from baker.iso_art import _write_map
        old,oldmeta=make_frame(points,enriched,entry,return_meta=True,use_prepared=False,showcase_baseline=True)
        assert oldmeta["rect"] == meta["rect"] and oldmeta["geo"] == meta["geo"]
        for stage,this,profile in (("before",old,""),("after",frame,"jining-showcase")):
            folder=comparison/stage
            folder.mkdir(parents=True,exist_ok=True)
            _write_map(plan,enriched,19,entry["city"],folder/"iso.json",points,this.project,this.ground,this.foreground,
                       "2026-10-21.0",[],False,art_source="tinyworlds-jining-showcase" if profile else "tinyworlds-downloaded-original",
                       vertical_pixels_per_metre=this.vertical_pixels_per_metre,surface_profile=profile)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("data",type=Path)
    p.add_argument("cover",type=Path)
    p.add_argument("--comparison",type=Path)
    args=p.parse_args()
    prepare(args.data.resolve(),args.cover.resolve(),args.comparison)
