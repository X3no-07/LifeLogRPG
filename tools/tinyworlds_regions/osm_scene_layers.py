"""Map a local WGS84 OSM extract to Tinyworlds' vector layers without network."""
import argparse
import gzip
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from shapely import LineString, Polygon, Point, box, make_valid
from shapely.geometry import mapping

from baker.clients.osm import parse_osm_api_xml, parse_overpass
from baker.buildings_overlay import augment

LAYERS = ("building", "building_part", "segment", "water", "land", "land_use", "land_cover", "infrastructure")
POLYS = ("Polygon", "MultiPolygon")
ROADS = set("motorway trunk primary secondary tertiary residential unclassified living_street service pedestrian footway path cycleway track bridleway steps".split())
USE = set("park garden grass meadow farmland flowerbed allotments plant_nursery playground pitch track stadium cemetery grave_yard industrial railway construction quarry village_green recreation_ground zoo".split())


def value(x):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:m|米)?", str(x).strip())
    return float(m[1]) if m and 0 < float(m[1]) <= 2000 else None


def polygon(points, holes=()):
    if len(set(map(tuple, points))) < 3:
        return None
    p = Polygon(points, [h for h in holes if len(h)>3 and h[0]==h[-1]])
    return p if p.is_valid else make_valid(p)


def rings(geometry):
    if geometry is None or geometry.is_empty:
        return
    if geometry.geom_type in ("MultiPolygon", "GeometryCollection", "MultiLineString"):
        for s in geometry.geoms:
            yield from rings(s)
    else:
        yield geometry


def convert(xml, bbox, overlay=None):
    # Preserve the original OSM polygons, only clip at the render job boundary.
    area = box(*(bbox[k] for k in ("west","south","east","north")))
    out = {k:[] for k in LAYERS}

    def add(layer, geometry, types, **props):
        if geometry is None or geometry.is_empty or not geometry.intersects(area):
            return
        for s in rings(geometry.intersection(area)):
            if s.geom_type in types:
                out[layer].append(dict(props, geo=json.dumps(mapping(s),separators=(",",":"))))

    add("land",area,POLYS,subtype="land",kind="land")
    data=parse_overpass(parse_osm_api_xml(xml))
    release=""
    if overlay:
        data, release=augment(data,"济宁",overlay)
    for b in data["buildings"]:
        if b.get("part"):
            continue  # no reliable part-to-parent links in the local extract
        t=b.get("tags") or {}
        pts=b["nodes"]
        ident=hashlib.sha256(repr(pts).encode()).hexdigest()[:18]
        add("building",polygon(pts),POLYS,id="building-"+ident,
            name=b.get("name"),kind=t.get("building:use") or t.get("building") or b.get("class") or "yes",
            subtype=b.get("subtype"),height=value(t.get("height")) or value(b.get("height_m")),
            floors=value(t.get("building:levels")) or (value(b.get("levels")) if b.get("levels",1)!=1 else None),
            roof_shape=t.get("roof:shape") or b.get("roof_shape"),roof_height=value(t.get("roof:height")),
            roof_color=t.get("roof:colour"),facade_color=t.get("building:colour"),facade_material=t.get("building:material"))
    for obj in data["water"]:
        pts=obj["nodes"]
        if len(pts)>=4 and pts[0]==pts[-1]:
            add("water",polygon(pts,obj.get("holes",[])),POLYS,subtype="lake",kind="lake",name=obj.get("name"))
        elif len(pts)>=2 and obj.get("type")=="river":
            add("water",LineString(pts),("LineString",),subtype="river",kind="river",name=obj.get("name"))
    root=ET.fromstring(xml)
    nodes={n.get("id"):(float(n.get("lon")),float(n.get("lat"))) for n in root.iter("node")}
    for nd in root.iter("node"):
        t={v.get("k"):v.get("v") for v in nd.iter("tag")}
        if t.get("natural")=="tree":
            add("land",Point(nodes[nd.get("id")]),("Point",),subtype="tree",kind="tree")
    for way in root.iter("way"):
        t={v.get("k"):v.get("v") for v in way.iter("tag")}
        refs=[v.get("ref") for v in way.iter("nd")]
        coords=[nodes[x] for x in refs if x in nodes]
        if len(coords)<2:
            continue
        name=t.get("name")
        high=t.get("highway","")
        cls=high.removesuffix("_link")
        is_ring=len(coords)>=4 and len(coords)==len(refs) and refs[0]==refs[-1]
        if cls in ROADS and not (is_ring and t.get("area")=="yes"):
            add("segment",LineString(coords),("LineString",),subtype="road",kind=cls,
                subclass="link" if high!=cls else t.get("service") or t.get("footway"),
                bridge=t.get("bridge") not in (None,"no"),width=value(t.get("width")),name=name)
        elif t.get("railway") in ("rail","light_rail","tram","narrow_gauge") and t.get("tunnel") not in ("yes","building_passage"):
            add("segment",LineString(coords),("LineString",),subtype="rail",kind=t["railway"],name=name)
        elif t.get("natural")=="tree_row":
            add("land",LineString(coords),("LineString",),subtype="tree",kind="tree_row")
        if not is_ring:
            continue
        p=polygon(coords)
        if t.get("landuse")=="forest" or t.get("natural")=="wood":
            add("land_cover",p,POLYS,subtype="forest",kind="forest")
        elif t.get("natural") in ("scrub","grassland","wetland"):
            c={"scrub":"shrub","grassland":"grass","wetland":"wetland"}[t["natural"]]
            add("land_cover",p,POLYS,subtype=c,kind=c)
        elif t.get("natural")=="water" or t.get("leisure")=="swimming_pool":
            if t.get("leisure")=="swimming_pool":
                add("water",p,POLYS,subtype="lake",kind="swimming_pool",name=name)
        elif t.get("amenity")=="parking":
            add("infrastructure",p,POLYS,subtype="transit",kind="parking")
        else:
            k=t.get("leisure") or t.get("landuse") or (high if t.get("area")=="yes" else "")
            if k in USE or k=="pedestrian":
                add("land_use",p,POLYS,subtype="park" if k=="park" else "land_use",
                    kind=k,name=name,sport=t.get("sport"))
    return out,release


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("osm",type=Path)
    parser.add_argument("job",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--jining-overlay",type=Path)
    a=parser.parse_args()
    with (gzip.open if a.osm.suffix==".gz" else open)(a.osm,"rt",encoding="utf-8-sig") as f:
        xml=f.read()
    layers,release=convert(xml,json.loads(a.job.read_text())["bbox"],a.jining_overlay)
    a.out.write_text(json.dumps(layers,ensure_ascii=False,separators=(",",":")))
    print({k:len(v) for k,v in layers.items()},"Overture supplement:",release or "none")

if __name__=="__main__":
    main()
