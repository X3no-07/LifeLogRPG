"""Render the diary corridor as a native low-resolution, oblique OSM pixel map."""
import json,math,random
from PIL import Image,ImageDraw
from baker.building_art import art
from baker.building_style import archetype

W,H=800,489
def render(plan,osm,duration,city,path,*,building_release="",buffer_m=0,events=(),locked_events=False,downloaded_region=None,require_tinyworlds=False):
    route=[(p["lon"],p["lat"]) for p in plan["waypoints"]]
    if downloaded_region:
        from .desktop_tinyworlds import make_frame
        from .regional_showcase import prepared_frame, has_satellite_layer
        frame=None if buffer_m else prepared_frame(route,downloaded_region)
        prepared=frame is not None
        height_counts=None
        overture_ocean=False
        terrain_meta=None
        if not prepared:
            frame, meta = make_frame(route,osm,downloaded_region,buffer_m,use_prepared=False,return_meta=True)
            height_counts=meta.get("height_counts")
            overture_ocean=bool(meta.get("overture_ocean"))
            terrain_meta=meta.get("terrain")
        source="tinyworlds-jining-showcase" if prepared else "tinyworlds-downloaded-original"
        surface_profile=("jining-showcase" if downloaded_region.get("id")=="jining-schools" else
                         ("regional-esa" if has_satellite_layer(downloaded_region) else "regional-osm"))
        return _write_map(plan,osm,duration,city,path,route,frame.project,frame.ground,frame.foreground,
            building_release,events,locked_events,art_source=source,
            vertical_pixels_per_metre=frame.vertical_pixels_per_metre,surface_profile=surface_profile,
            height_counts=height_counts,overture_ocean=overture_ocean,terrain=terrain_meta)
    if not buffer_m:
        from .westlake_art import open_frame, open_region_frame
        frame = open_frame(route) if city == "杭州" else None
        source = "tinyworlds-westlake-original"
        if not frame:
            frame = open_region_frame(route)
            source = "tinyworlds-regional-original"
        if frame:
            return _write_map(plan, osm, duration, city, path, route, frame.project,
                frame.ground, frame.foreground, building_release, events, locked_events,
                art_source=source, vertical_pixels_per_metre=frame.vertical_pixels_per_metre)
    if require_tinyworlds:
        raise ValueError("这条路线没有可用的 Tinyworlds 地图。请下载路线所在地区，选中标有「已下载」的地图，再重新确认路线。")
    lon,lat=route[0]
    cx=math.cos(math.radians(lat))*111195
    # For a pedestrian map use a 30-degree cartographic rotation and oblique elevation.
    def raw(loc):
        dx=(loc[0]-lon)*cx; dy=(lat-loc[1])*111195
        return .866*dx-.5*dy,.61*(.5*dx+.866*dy)
    xx,yy=zip(*map(raw,route))
    scale=min(650/max(max(xx)-min(xx),1),323/max(max(yy)-min(yy),1),1.15)
    a,b=(max(xx)+min(xx))/2,(max(yy)+min(yy))/2
    def project(p):
        x,y=raw(p)
        return round((x-a)*scale+W*.5),round((y-b)*scale+H*.52)
    def geom(f): return [project(p) for p in f["nodes"]]
    def visible(p):
        return p and min(x for x,y in p)<W+90 and max(x for x,y in p)>-90 and min(y for x,y in p)<H+100 and max(y for x,y in p)>-85
    base=Image.new("RGB",(W,H),"#a9ad84")
    d=ImageDraw.Draw(base)
    for y in range(0,H,4):
        for x in range((y*17)%19,W,19):
            if (x*9+y*5)%11<5: d.point((x,y),fill="#b7ba91")
    for f in osm.get("green",[])+osm.get("ground",[]):
        g=geom(f)
        if len(g)>=3 and visible(g):
            k=f.get("kind")
            d.polygon(g,fill="#789773" if k in ("park","forest","grass") else "#b9b8a0",outline="#819775" if k in ("park","forest","grass") else "#a8a68d")
    water=Image.new("1",(W,H))
    wd=ImageDraw.Draw(water)
    for f in osm.get("water",[]):
        g=geom(f)
        if len(g)<2 or not visible(g): continue
        if len(g)>3 and (g[0]==g[-1] or f.get("is_area")):
            wd.polygon(g,fill=1)
        else:
            wd.line(g, fill=1,width=3)
    base.paste("#426f82",mask=water)
    d=ImageDraw.Draw(base)
    rng=random.Random(81)
    for i in range(3200):
        x,y=rng.randrange(1,W-12),rng.randrange(H)
        if water.getpixel((x,y)) and water.getpixel((x+9,y)):
            d.line([(x,y),(x+rng.randint(2,9),y)],fill=rng.choice(["#5b8995","#507f90","#477c8a"]),width=1)
    major={"trunk","primary","secondary","tertiary"}
    minor={"residential","service","unclassified","living_street"}
    for mode in range(2):
        for f in osm.get("roads",[]):
            k=f.get("highway_type")
            if k in ("proposed","construction","raceway","motorway_link"): continue
            g=geom(f)
            if not visible(g) or len(g)<2: continue
            w=7 if k in major else 4 if k in minor else 2
            if mode==0: d.line(g,fill="#899083",width=w+2,joint="curve")
            else: d.line(g,fill="#d1c4a5" if k in major else "#c4c0aa" if k in minor else "#b3b29b",width=w,joint="curve")
    front=Image.new("RGBA",(W,H))
    fd=ImageDraw.Draw(front)
    build=[]
    shadows=Image.new("L",(W,H)); sd=ImageDraw.Draw(shadows)
    for f in osm.get("buildings",[]):
        pts=geom(f)
        if len(pts)<3 or not visible(pts): continue
        span=max(max(x for x,y in pts)-min(x for x,y in pts),max(y for x,y in pts)-min(y for x,y in pts))
        if span<2: continue
        lev=f.get("levels",1)
        metres=f.get("height_m")
        if metres:
            lev=metres/3.0
        tall=max(3,min(80 if metres else 55,round((7+4*lev)*max(.34,scale))))
        key=sum(f["nodes"][0])*1000000
        depth=max(y for x,y in pts)
        build.append((depth,pts,tall,int(key*307),archetype(f)))
        dx,dy=round(tall*.51),round(tall*.24)
        shifted=[(x+dx,y+dy) for x,y in pts]
        sd.polygon(shifted,fill=76)
        for i in range(len(pts)):
            j=(i+1)%len(pts)
            sd.polygon([pts[i],pts[j],shifted[j],shifted[i]],fill=76)
    # Do not cast land shadows across water.
    shadows.paste(0,mask=water)
    base.paste("#494c49",mask=shadows)
    d=ImageDraw.Draw(base)
    plants=[]
    for obj in osm.get("green",[]):
        pts=geom(obj)
        if not visible(pts) or len(pts)<4: continue
        left=max(2,min(x for x,y in pts)); right=min(W-3,max(x for x,y in pts))
        top=max(2,min(y for x,y in pts)); bottom=min(H-3,max(y for x,y in pts))
        if right-left<7 or bottom-top<7: continue
        for _ in range(min(68,(right-left)*(bottom-top)//195)):
            x,y=rng.randint(left,right),rng.randint(top,bottom)
            if base.getpixel((x,y))==(120,151,115):
                plants.append((y,x,rng.randint(2,4)))
    for depth,typ,thing in sorted([(b[0],0,b) for b in build]+[(p[0],1,p) for p in plants],key=lambda item:item[0]):
        if typ:
            y,x,r=thing
            fd.ellipse((x-1,y-1,x+r+2,y+1),fill="#62795e")
            fd.rectangle((x,y-3,x+1,y),fill="#676950")
            fd.ellipse((x-r,y-r*2-2,x+r,y-2),fill="#51765d")
            fd.ellipse((x-r,y-r*2-2,x+r-2,y-4),fill="#698b66")
            fd.point((x-1,y-r*2-1),fill="#8bab74")
            continue
        _,pts,tall,seed,kind=thing
        art(fd,pts,tall,seed,kind)
    if buffer_m:
        # Clip the finished map layers to a 50 m ground-plane corridor.
        # Project in the same rotated space; y is foreshortened by .61.
        mask=Image.new("1",(W,H)); md=ImageDraw.Draw(mask)
        r=max(2,round(buffer_m*scale))
        sy=max(2,round(r*.61))
        for u,v in zip(route,route[1:]):
            a0,b0=project(u); a1,b1=project(v)
            dx,dy=a1-a0,(b1-b0)/.61
            norm=math.hypot(dx,dy)
            if norm>0:
                ox,oy=round(-dy*r/norm),round(dx*r*.61/norm)
                md.polygon([(a0+ox,b0+oy),(a1+ox,b1+oy),(a1-ox,b1-oy),(a0-ox,b0-oy)],fill=1)
            md.ellipse((a0-r,b0-sy,a0+r,b0+sy),fill=1)
            md.ellipse((a1-r,b1-sy,a1+r,b1+sy),fill=1)
        bg=Image.new("RGB",(W,H),"#24373a"); bg.paste(base,mask=mask); base=bg
        fg=Image.new("RGBA",(W,H)); fg.paste(front,mask=mask); front=fg
    return _write_map(plan, osm, duration, city, path, route, project, base, front,
        building_release, events, locked_events, vertical_pixels_per_metre=(4.0/3.0)*max(.34,scale))


def _write_map(plan,osm,duration,city,path,route,project,base,front,
               building_release,events,locked_events,art_source="procedural",vertical_pixels_per_metre=0.0,surface_profile="",height_counts=None,overture_ocean=False,terrain=None):
    final=base.copy()
    if art_source == "procedural":
        final.paste(front,mask=front.getchannel("A"))
    base.save(path.with_name("iso-ground.png"))
    front.save(path.with_name("iso-front.png"))
    final.save(path.with_name("iso-cover.png"))
    divisor=plan["waypoints"][-1]["m"]
    if events:
        from .diary_events import map_timeline
        timed,intervals=map_timeline(plan["waypoints"],plan["stops"],events,duration,locked=locked_events)
        points=[[*project(route[i]),t] for i,t in timed]
    elif divisor==0:
        # Explicit stationary scenes (e.g. either end of a cross-area cut).
        px,py=project(route[0])
        points=[[px,py,0.0],[px,py,duration]]
    else:
        points=[[*project((p["lon"],p["lat"])),p["m"]/divisor*duration] for p in plan["waypoints"]]
    if terrain and len(points)>1 and (events or len(route)>1):
        from .zero_key import meters
        src=[route[i] for i,_ in timed] if events else route
        projected=[]
        for a,b,p,q in zip(src,src[1:],points,points[1:]):
            projected.append(p)
            pieces=min(200,max(1,math.ceil(meters(a,b)/15)))
            for i in range(1,pieces):
                u=i/pieces
                projected.append([*project((a[0]+u*(b[0]-a[0]),a[1]+u*(b[1]-a[1]))),p[2]+u*(q[2]-p[2])])
        points=[*projected,points[-1]]
    payload=dict(w=base.width,h=base.height,city=city,art_source=art_source,surface_profile=surface_profile,overture_ocean=overture_ocean,
        vertical_pixels_per_metre=vertical_pixels_per_metre,meters=plan["total_m"],duration=duration,building_release=building_release,height_layer=osm.get("height_layer",""),
        points=points,
        stops=[[s["name"],*project((next(p for p in plan["waypoints"] if p["osm_node"]==s["route_node"] and abs(p["m"]-s["arrival_m"])<.01)["lon"],
          next(p for p in plan["waypoints"] if p["osm_node"]==s["route_node"] and abs(p["m"]-s["arrival_m"])<.01)["lat"]))] for s in plan["stops"]])
    if events:
        payload["events"]=intervals
    if terrain:
        payload["terrain"]={**terrain,"source":"Mapzen / AWS Terrain Tiles"}
    if height_counts is not None:
        payload["height_counts"]=height_counts
    path.write_text(json.dumps(payload,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
