"""Draw a small offline, north-up map with a reversible lon/lat transform."""
import math
import sqlite3
import xml.etree.ElementTree as ET
from contextlib import closing
from pathlib import Path
from PIL import Image, ImageDraw

from .city_pack import _extract
from .clients.osm import parse_osm_api_xml, parse_overpass
from .modes.zero_key_text import _read_osm, WEST_LAKE_BBOX
from .route_review import open_index

BOUNDS_JINING=(116.58229,35.39316,116.61871,35.42284)
CENTER_SHANGHAI=(121.4790,31.2344)

def get_pin_map(city, cached, output_dir, request):
    output=Path(output_dir)
    if not output.is_absolute() or not output.is_dir():
        raise ValueError("找不到地图预览目录。")
    if city=="上海":
        cx,cy=CENTER_SHANGHAI
        x,y=request.get("lon"),request.get("lat")
        if type(x) in (float,int) and type(y) in (float,int) and 120.7<x<122.1 and 30.6<y<32.0:
            cx,cy=x,y
        dx,dy=.014,.010
        bounds=(cx-dx,cy-dy,cx+dx,cy+dy)
        with closing(sqlite3.connect(cached.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            root=_extract(db,*bounds)
        xml=ET.tostring(root,encoding="unicode")
    else:
        xml=_read_osm(cached)
        if city in ("杭州","济宁"):
            bounds=WEST_LAKE_BBOX if city=="杭州" else BOUNDS_JINING
        else:
            root=ET.fromstring(xml)
            limits=root.find("bounds")
            if limits is not None:
                bounds=tuple(float(limits.attrib[k]) for k in ("minlon","minlat","maxlon","maxlat"))
            else:
                nodes=[(float(n.attrib["lon"]),float(n.attrib["lat"])) for n in root.iter("node")]
                if not nodes: raise ValueError("这片离线地图没有可选地点。")
                xs,ys=zip(*nodes)
                bounds=min(xs),min(ys),max(xs),max(ys)
            if bounds[2]<=bounds[0] or bounds[3]<=bounds[1]:
                raise ValueError("地区地图包的边界无效。")
    w,s,e,n=bounds
    data=parse_overpass(parse_osm_api_xml(xml))
    from .buildings_overlay import augment
    data,building_release=augment(data,city,cached.parent,map_path=cached)
    view_only=request.get("action")=="local_map"
    if not view_only and not data.get("roads"): raise ValueError("这片离线地图没有道路，无法选点。")
    from .water_repair import mapped_piers, with_cached_surfaces
    data,_,has_ocean=with_cached_surfaces(data,cached,bounds)
    size=(1040, min(1000,max(650,round(1040*(n-s)/((e-w)*math.cos(math.radians((s+n)/2)))))))
    width,height=size
    def project(lon,lat): return ((lon-w)/(e-w)*width,(n-lat)/(n-s)*height)
    def way(f): return [project(*p) for p in f.get("nodes",[])]
    pic=Image.new("RGB",size,"#26373a"); draw=ImageDraw.Draw(pic)
    for f in data.get("green",[]):
        q=way(f)
        if len(q)>2: draw.polygon(q,fill="#365748")
    for f in data.get("water",[]):
        q=way(f)
        if len(q)<2: continue
        if q[0]==q[-1] and len(q)>3:
            if f.get("holes"):
                mask=Image.new("1",size)
                md=ImageDraw.Draw(mask)
                md.polygon(q,fill=1)
                for hole in f["holes"]:
                    md.polygon([project(*p) for p in hole],fill=0)
                pic.paste("#2d5368",(0,0,width,height),mask)
            else:
                draw.polygon(q,fill="#2d5368")
        else: draw.line(q,fill="#2d5368",width=4)
    for pier in mapped_piers(xml):
        q=way(pier)
        if pier["area"]: draw.polygon(q,fill="#738782")
        else: draw.line(q,fill="#738782",width=3)
    for f in data.get("buildings",[]):
        q=way(f)
        if len(q)>2: draw.polygon(q,fill="#3f5356")
    for f in sorted(data["roads"],key=lambda o:o.get("highway_type") in ("primary","secondary","tertiary")):
        q=way(f)
        if len(q)<2: continue
        kind=f.get("highway_type")
        if kind in ("construction","proposed"): continue
        px=7 if kind in ("primary","secondary","tertiary") else 4 if kind in ("residential","service","unclassified") else 3
        color="#b3b8a8" if px==7 else "#738782" if px==4 else "#607875"
        draw.line(q, fill=color,width=px,joint="curve")
    labels=[]
    with open_index(cached) as idx:
        choices=[]
        for name, variants in idx.names.items():
            for rank,kind,ident,(lon,lat),category in variants:
                if w<lon<e and s<lat<n:
                    score=(name==request.get("focus_name"),category in ("commercial","shopping","bus_stop") and city=="济宁",rank)
                    choices.append((score,name,lon,lat,category))
        used_names=set()
        for _,name,lon,lat,category in sorted(choices,key=lambda v:(v[0],v[1]),reverse=True):
            x,y=project(lon,lat)
            if name in used_names or not (50<x<width-60 and 30<y<height-30): continue
            if any((x-u)**2+(y-v)**2<105**2 for _,u,v,_ in labels): continue
            used_names.add(name)
            labels.append((name,x,y,category))
            if len(labels)>=26: break
    out=output/"pin-map.png"
    pic.save(out)
    x,y=request.get("lon"),request.get("lat")
    label=request.get("focus_name")
    focus={"lon":float(x),"lat":float(y),"name":label[:95]} if (
        (view_only or request.get("action")=="cross_pin_map") and type(x) in (int,float) and type(y) in (int,float) and w<=x<=e and s<=y<=n
        and isinstance(label,str) and label.strip()) else {}
    return {"map_path":str(out),"bbox":list(bounds),"building_release":building_release,
            "overture_ocean":has_ocean,"preview_only":view_only,"focus":focus,
            "labels":[[name,x/width,y/height,cat] for name,x,y,cat in labels]}
