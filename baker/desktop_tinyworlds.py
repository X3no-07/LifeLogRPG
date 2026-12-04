"""Run the original Tinyworlds pixel renderer locally against downloaded OSM."""
import json
import math
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageDraw

from .regional_heights import illustrative_height
from .westlake_art import Frame, WIDTH, HEIGHT, _map_point


def _positive(v, maximum=400):
    try:
        p=float(str(v).strip().removesuffix("m"))
        if math.isfinite(p) and 0<p<=maximum:
            return p
    except (TypeError,ValueError):
        pass
    return None


def _osm_metres(value, maximum=400):
    """Read OSM metre values and explicit ft/in values, not ambiguous strings."""
    import re
    raw=str(value or "").strip().lower()
    metres=_positive(raw,maximum)
    if metres is not None:
        return metres
    feet=re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:ft|feet)",raw)
    imperial=re.fullmatch(r"""(\d+)'\s*(\d{1,2})?"?""",raw)
    if feet:
        return _positive(float(feet.group(1))*.3048,maximum)
    if imperial and int(imperial.group(2) or 0)<12:
        return _positive(float(imperial.group(1))*.3048+float(imperial.group(2) or 0)*.0254,maximum)
    return None


def _props(obj):
    return {t.get("k"):t.get("v","") for t in obj.findall("tag")}


def local_features(osm, xml=None, *, infer_missing_heights=False):
    green,water,roads,buildings=[],[],[],[]
    for f in osm.get("green",[])+osm.get("ground",[]):
        if len(f["nodes"])>=3:green.append({"nodes":f["nodes"],"kind":f.get("kind","park")})
    for f in osm.get("water",[]):
        pts=f.get("nodes",[])
        closed=len(pts)>=4 and pts[0]==pts[-1]
        if closed or (len(pts)>=2 and f.get("type") in ("river","canal")):
            water.append({"nodes":pts,"holes":[p for p in f.get("holes",[]) if len(p)>=4 and p[0]==p[-1]],"area":closed,"ocean":f.get("type")=="ocean"})
    for f in osm.get("roads",[]):
        tags=f.get("tags") or {}
        roads.append({"kind":f.get("highway_type","road"),"nodes":f["nodes"],
                      "bridge":tags.get("bridge") not in (None,"no"),"width":_positive(tags.get("width"),60)})
    for f in osm.get("buildings",[]):
        pts=f.get("nodes") or []
        if len(pts)<4 or pts[0]!=pts[-1]:continue
        tags=f.get("tags") or {}
        part=bool(f.get("part"))
        recorded_height = _osm_metres(tags.get("height"))
        recorded_floors = _positive(tags.get("building:levels"), 100)
        # Do not extrude every mapped sub-wing: only 3D parts with evidence.
        if part and (not infer_missing_heights or not (recorded_height or recorded_floors)):
            continue
        base = (_osm_metres(tags.get("min_height")) or
                (_positive(tags.get("building:min_level"),99) or 0)*3.3) if part else 0
        top = recorded_height or ((recorded_floors*3.3+1) if recorded_floors else None)
        if part and top is not None and base>=top:
            continue
        supplement_height = _positive(f.get("height_m"))
        supplement_floors = (_positive(f.get("levels"), 100)
                              if f.get("floors_known") else None)
        height, floors, basis = None, None, "default"
        if recorded_height:
            height, basis = recorded_height, "osm_height"
        elif recorded_floors:
            floors, basis = recorded_floors, "osm_levels"
        elif supplement_height:
            height, basis = supplement_height, "supplement"
        elif supplement_floors:
            floors, basis = supplement_floors, "supplement"
        elif infer_missing_heights:
            height = illustrative_height(f)
            if height is not None:
                basis = "illustrative"
        buildings.append({"nodes":pts,"holes":f.get("holes",[]),"kind":tags.get("building:use") or tags.get("building") or f.get("class"),
           "height":height, "floors":floors, "height_basis":basis, "base":base, "part":part,
           "roof_shape":tags.get("roof:shape"),
           "roof_height":_osm_metres(tags.get("roof:height")),"facade_color":tags.get("building:colour"),
           "facade_material":tags.get("building:material"),"roof_color":tags.get("roof:colour")})
    trees=[]
    piers=[]
    if xml:
        root=ET.fromstring(xml)
        from .water_repair import mapped_piers
        piers=mapped_piers(root)
        all_nodes={n.get("id"):(float(n.get("lon")),float(n.get("lat"))) for n in root.iter("node")}
        for n in root.iter("node"):
            if n.find("tag[@k='natural'][@v='tree']") is not None:trees.append(all_nodes[n.get("id")])
        for w in root.iter("way"):
            t=_props(w)
            if t.get("railway") in ("rail","light_rail","tram","narrow_gauge"):
                path=[all_nodes[n.get("ref")] for n in w.iter("nd") if n.get("ref") in all_nodes]
                if len(path)>=2:roads.append({"kind":"tram" if t["railway"]=="tram" else "rail","nodes":path,"bridge":t.get("bridge") not in (None,"no")})
            veg=t.get("natural") or t.get("landuse")
            if veg in ("wood","forest","scrub","grassland","wetland","meadow","farmland","sand"):
                path=[all_nodes[n.get("ref")] for n in w.iter("nd") if n.get("ref") in all_nodes]
                if len(path)>=4 and path[0]==path[-1]:
                    green.append({"nodes":path,"kind":"crop" if veg=="farmland" else veg})
    return {"green":green,"water":water,"roads":roads,"buildings":buildings,"trees":trees,"piers":piers}


def _clip_band(base,front,pts,scale,radius):
    mask=Image.new("1",base.size)
    d=ImageDraw.Draw(mask)
    r=max(2,radius*scale*math.sqrt(2))
    ry=r*.5
    for a,b in zip(pts,pts[1:]):
        dx,dy=b[0]-a[0],(b[1]-a[1])*2
        l=math.hypot(dx,dy)
        if l>0:
            ox,oy=-dy*r/l,dx*ry/l
            d.polygon([(a[0]+ox,a[1]+oy),(b[0]+ox,b[1]+oy),(b[0]-ox,b[1]-oy),(a[0]-ox,a[1]-oy)],fill=1)
    for x,y in pts:d.ellipse((x-r,y-ry,x+r,y+ry),fill=1)
    bg=Image.new("RGBA",base.size,"#24373a");bg.paste(base,mask=mask)
    fg=Image.new("RGBA",front.size);fg.paste(front,mask=mask)
    return bg,fg


def make_frame(route,osm,entry,buffer_m=0,*,return_meta=False,use_prepared=True,showcase_baseline=False):
    from .modes.zero_key_text import _read_osm
    from .regional_showcase import has_satellite_layer, load_surface, prepared_frame
    from .regional_surfaces import mapped_surfaces
    if use_prepared and not buffer_m and not return_meta:
        cached = prepared_frame(route, entry)
        if cached is not None:
            return cached
    root=Path(__file__).resolve().parent.parent
    node=root/"node"/"node.exe" if os.name=="nt" else shutil.which("node")
    script=root/"runtime_tinyworlds"/"build_region.mjs"
    if not node or not Path(node).is_file() or not script.is_file():
        raise ValueError("Tinyworlds 渲染组件不全。请完整解压新的 Windows 试玩包。")
    bounds=entry.get("bbox")
    if not isinstance(bounds,list) or len(bounds)!=4 or not all(type(v) in (int,float) and math.isfinite(v) for v in bounds):
        raise ValueError("地区地图没有有效边界，请重新下载。")
    w,s,e,n=bounds
    if not all(w-.0002<=x<=e+.0002 and s-.0002<=y<=n+.0002 for x,y in route):
        raise ValueError("路线出了已下载范围，请调整路线或另下载附近地区。")
    xml=_read_osm(Path(entry["map_path"]))
    allow_water_fallback = False
    ocean=False
    if not showcase_baseline:
        from .water_repair import incomplete_ids, with_cached_surfaces
        osm,seen,ocean=with_cached_surfaces(osm,Path(entry["map_path"]),bounds)
        allow_water_fallback=bool(set(incomplete_ids(xml.encode() if isinstance(xml,str) else xml))-seen)
    use_height_estimates = str(entry.get("id", "")).startswith("pack-") and not showcase_baseline
    features=local_features(osm,xml,infer_missing_heights=use_height_estimates)
    try:
        extra_surface=[f for f in load_surface(entry) if f["kind"]!="lake" or allow_water_fallback
                       or entry.get("id")=="jining-schools"]
    except (OSError,ValueError,TypeError,KeyError):
        extra_surface=[]
    if showcase_baseline:
        features.update(surfaces=[],profile="",framing="jining-showcase")
    elif entry.get("id")=="jining-schools":
        # The curated example includes its own mapped parcels and avoids drawing them twice.
        features.update(surfaces=extra_surface or mapped_surfaces(xml),profile="jining-showcase")
    else:
        mapped=mapped_surfaces(xml)
        try:
            from .vegetation import reconcile
            features["green"],mapped,extra_surface=reconcile(features["green"],mapped,extra_surface,bounds,
                satellite_available=has_satellite_layer(entry))
        except (ImportError,ValueError,TypeError):
            pass
        features.update(surfaces=[*extra_surface,*mapped],profile="regional-art")
    from .elevation import load as load_elevation, sample as elevation_at
    terrain=None if showcase_baseline else load_elevation(Path(entry["map_path"]),bounds)
    if terrain:
        features["elevation"]=terrain
    with tempfile.TemporaryDirectory(prefix="lifelog-tinyworlds-") as work:
        d=Path(work)
        inp=d/"job.json"
        inp.write_text(json.dumps({**features,"bounds":bounds,"route":route},separators=(",",":")),encoding="utf-8")
        try:
            r=subprocess.run([str(node),str(script),str(inp),str(d)],capture_output=True,timeout=50,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            if r.returncode:raise ValueError("Tinyworlds 未能画出该区，请缩短路线或重新下载。")
            out=json.loads((d/"scene.json").read_text(encoding="utf-8"))
            out["overture_ocean"]=ocean
            geo,rect=out["geo"],out["rect"]
            terrain_meta=out.get("terrain")
            ocean_at=None
            if terrain_meta and ocean:
                from shapely import Polygon, union_all, prepare
                from shapely import contains_xy
                ocean_at=union_all([Polygon(f["nodes"],f.get("holes",[]))
                                    for f in osm.get("water",[]) if f.get("type")=="ocean"])
                prepare(ocean_at)
            def project(pos):
                x,y=_map_point(*pos,geo)
                if terrain_meta:
                    z=0 if ocean_at is not None and contains_xy(ocean_at,*pos) else max(0,elevation_at(terrain,*pos)-terrain_meta["datum"])
                    extra=min(terrain_meta.get("max_extra_m",0),z*(terrain_meta.get("visual_scale",1)-1))
                    y-=(z+extra)*geo["kz"]
                return x-rect["x0"],y-rect["y0"]
            ground=Image.frombytes("RGBA",(WIDTH,HEIGHT),(d/"ground.rgba").read_bytes())
            front=Image.frombytes("RGBA",(WIDTH,HEIGHT),(d/"front.rgba").read_bytes())
            # Tinyworlds uses ocean as the initial ground kind. A missing map
            # area must not depict water: crop the raster to verified coverage.
            if terrain_meta:
                cover=ground.getchannel("A")
            else:
                cover=Image.new("1",ground.size)
                ImageDraw.Draw(cover).polygon([project(p) for p in ((w,s),(e,s),(e,n),(w,n))],fill=1)
            backdrop=Image.new("RGBA",ground.size,"#25373a")
            inside=Image.new("RGBA",ground.size,"#25373a");inside.alpha_composite(ground)
            backdrop.paste(inside,mask=cover)
            overlay=Image.new("RGBA",front.size);overlay.paste(front,mask=cover);front=overlay
            if buffer_m:backdrop,front=_clip_band(backdrop,front,list(map(project,route)),geo["k"],buffer_m)
            frame=Frame(backdrop,front,project,geo["kz"])
            return (frame,out) if return_meta else frame
        except subprocess.TimeoutExpired:
            raise ValueError("Tinyworlds 绘图超时，请缩短路线。") from None
