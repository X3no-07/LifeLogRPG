"""Map a local WGS84 OSM extract to Tinyworlds' vector layers without network."""
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET

from shapely.affinity import scale
from shapely import LineString, Polygon, Point, box, make_valid, contains_xy, prepare
from shapely.geometry import mapping
from shapely.ops import unary_union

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


def canopy_points(canopies, dry, bbox, blocked=()):
    """Deterministic illustrative tree positions, only within observed canopy.

    WorldCover samples are land-cover evidence, not surveyed individual trees.
    Preserve holes and omit mapped water/buildings; roads never seed a point.
    """
    if not canopies:
        return []
    mask=unary_union(canopies).intersection(dry)
    if blocked and not mask.is_empty:
        exclusions=[p for p in blocked if p is not None and not p.is_empty and p.intersects(mask)]
        if exclusions:
            mask=mask.difference(unary_union(exclusions))
    if mask.is_empty:
        return []
    w,s,e,n=mask.bounds
    y_m=111_195
    x_m=y_m*math.cos(math.radians((bbox["north"]+bbox["south"])/2))
    spacing=max(16.,math.sqrt((e-w)*x_m*(n-s)*y_m/8500))
    dx,dy=spacing/x_m,spacing/y_m
    xs,ys=[],[]
    for j in range(math.floor(s/dy),math.ceil(n/dy)):
        for i in range(math.floor(w/dx),math.ceil(e/dx)):
            seed=hashlib.blake2s(f"{i}:{j}".encode(),digest_size=4).digest()
            xs.append((i+.18+.64*int.from_bytes(seed[:2],"little")/65535)*dx)
            ys.append((j+.18+.64*int.from_bytes(seed[2:],"little")/65535)*dy)
    prepare(mask)
    return [(x,y) for x,y,keep in zip(xs,ys,contains_xy(mask,xs,ys)) if keep]


def convert(xml, bbox, overlay=None, *, scene_data=None, supplemental_surfaces=(), height_counts=None):
    """Only translate measured/cached shapes. Upstream draws the actual streets."""
    # Preserve the original OSM polygons, only clip at the render job boundary.
    area = box(*(bbox[k] for k in ("west","south","east","north")))
    out = {k:[] for k in LAYERS}
    canopies=[]
    blocked=[]

    def add(layer, geometry, types, **props):
        if geometry is None or geometry.is_empty or not geometry.intersects(area):
            return
        for s in rings(geometry.intersection(area)):
            if s.geom_type in types:
                out[layer].append(dict(props, geo=json.dumps(mapping(s),separators=(",",":"))))

    data=scene_data if scene_data is not None else parse_overpass(parse_osm_api_xml(xml))
    ocean=[]
    for f in data.get("water",[]):
        if f.get("type")=="ocean":
            geom=polygon(f["nodes"],f.get("holes",[]))
            if geom is not None and not geom.is_empty: ocean.append(geom)
    dry=area.difference(unary_union(ocean)) if ocean else area
    add("land",dry,POLYS,subtype="land",kind="land")
    release=""
    if overlay:
        data, release=augment(data,"济宁",overlay)
    stats=height_counts if height_counts is not None else {}
    stats.update(dict(osm_height=0,osm_levels=0,supplement=0,illustrative=0,default=0,mapped_parts=0))
    from baker.desktop_tinyworlds import _osm_metres
    for b in data.get("buildings",[]):
        t=b.get("tags") or {}
        pts=b["nodes"]
        if len(pts)<4 or pts[0]!=pts[-1]:
            continue
        marked=_osm_metres(t.get("height"))
        levels=value(t.get("building:levels"))
        if b.get("part") and not (marked or levels):
            continue  # don't fabricate height for an unmeasured overlapping building part
        source="osm_height" if marked else "osm_levels" if levels else "default"
        height=marked
        floors=levels
        if not (height or floors):
            height=value(b.get("height_m"))
            floors=value(b.get("levels")) if b.get("floors_known") else None
            if height or floors: source="supplement"
        ident=hashlib.sha256(repr(pts).encode()).hexdigest()[:18]
        old_count=len(out["building"])
        footprint=polygon(pts,b.get("holes",[]))
        blocked.append(footprint)
        add("building",footprint,POLYS,id="building-"+ident,
            name=b.get("name"),kind=t.get("building:use") or t.get("building") or b.get("class") or "yes",
            subtype=b.get("subtype"),height=height,floors=floors,
            min_height=(_osm_metres(t.get("min_height")) or (value(t.get("building:min_level")) or 0)*3.3) if b.get("part") else None,
            is_underground=t.get("location")=="underground",
            roof_shape=t.get("roof:shape") or b.get("roof_shape"),roof_height=_osm_metres(t.get("roof:height")),
            roof_color=t.get("roof:colour"),facade_color=t.get("building:colour"),facade_material=t.get("building:material"))
        added=len(out["building"])-old_count
        stats[source]+=added
        if b.get("part"):stats["mapped_parts"]+=added
    for obj in data.get("water",[]):
        pts=obj["nodes"]
        if obj.get("type")=="ocean":
            continue  # the original sea is the space outside land
        if len(pts)>=4 and pts[0]==pts[-1]:
            kind=obj.get("type") or "lake"
            surface=polygon(pts,obj.get("holes",[]))
            blocked.append(surface)
            add("water",surface,POLYS,subtype="lake",kind=kind,name=obj.get("name"))
        elif len(pts)>=2 and obj.get("type") in ("river","canal"):
            # An upstream water layer paints area features. Preserve the old
            # narrow mapped centerline when no banks were supplied.
            wgs=LineString(pts)
            east_scale=math.cos(math.radians((bbox["south"]+bbox["north"])/2))
            patch=scale(scale(wgs,xfact=east_scale,origin=(0,0)).buffer(2/111_195),
                        xfact=1/east_scale,origin=(0,0)).intersection(dry)
            add("water",patch,POLYS,subtype=obj["type"],kind=obj["type"],name=obj.get("name"))
    # Pass the measured land-cover layer through original categories, not old
    # custom parcel paint. Trim it to land so it never covers known seawater.
    cover={"forest":"forest","meadow":"grass","lawn":"grass","scrub":"shrub","wetland":"wetland"}
    for feature in supplemental_surfaces:
        k=cover.get(feature.get("kind"))
        geo=polygon(feature.get("nodes",[]),feature.get("holes",[]))
        if geo is None or geo.is_empty:continue
        geo=geo.intersection(dry)
        if k:
            add("land_cover",geo,POLYS,subtype=k,kind=k)
            if k=="forest":canopies.append(geo)
        elif feature.get("kind")=="lake":
            blocked.append(geo)
            add("water",geo,POLYS,subtype="lake",kind="lake",name=None)
    root=ET.fromstring(xml)
    nodes={n.get("id"):(float(n.get("lon")),float(n.get("lat"))) for n in root.iter("node")}
    for nd in root.iter("node"):
        t={v.get("k"):v.get("v") for v in nd.iter("tag")}
        if t.get("natural")=="tree":
            add("land",Point(nodes[nd.get("id")]),("Point",),subtype="tree",kind="tree")
    raw_lines={}
    for way in root.iter("way"):
        t={v.get("k"):v.get("v") for v in way.iter("tag")}
        refs=[v.get("ref") for v in way.iter("nd")]
        coords=[nodes[x] for x in refs if x in nodes]
        if len(coords)<2:
            continue
        if len(coords)==len(refs):raw_lines[way.get("id")]=coords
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
        if t.get("man_made")=="pier":
            shape=polygon(coords) if is_ring else LineString(coords)
            add("infrastructure",shape,(*POLYS,"LineString"),subtype="pier",kind="pier")
        if not is_ring:
            continue
        p=polygon(coords)
        if t.get("landuse")=="forest" or t.get("natural")=="wood":
            add("land_cover",p,POLYS,subtype="forest",kind="forest")
            if p is not None:canopies.append(p)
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
    # Wooded OSM multipolygons are real evidence too; never close incomplete
    # relation lines with invented boundaries. Carve out declared inner rings.
    from baker.clients.osm import _stitch_rings
    for rel in root.iter("relation"):
        t={v.get("k"):v.get("v") for v in rel.findall("tag")}
        if t.get("type")!="multipolygon" or not (t.get("landuse")=="forest" or t.get("natural")=="wood"):
            continue
        members=rel.findall("member")
        def shapes(roles):
            segments=[raw_lines[m.get("ref")] for m in members if m.get("type")=="way" and
                      m.get("role","") in roles and m.get("ref") in raw_lines]
            return [polygon(r) for r in _stitch_rings(segments) if len(r)>=4 and r[0]==r[-1]]
        outer=[p for p in shapes(("", "outer")) if p is not None]
        inner=[p for p in shapes(("inner",)) if p is not None]
        # Incomplete, mapped inner rings (known holes) make this relation
        # unsafe as canopy evidence.
        refs=[m.get("ref") for m in members if m.get("type")=="way" and m.get("role")=="inner"]
        if refs and (not inner or any(i not in raw_lines for i in refs)):
            continue
        if outer:
            p=unary_union(outer)
            if inner:p=p.difference(unary_union(inner))
            add("land_cover",p,POLYS,subtype="forest",kind="forest")
            canopies.append(p)
    for x,y in canopy_points(canopies,dry,bbox,blocked):
        add("land",Point(x,y),("Point",),subtype="tree",kind="tree",tree_source="canopy")
    return out,release
