"""Offline, segment-specific routing and replay staging. No timetable or live traffic."""
import heapq
import json
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

from .zero_key import DONT, meters, parse_osm, plan_diary, tags

MODES={"walking":"步行","bicycling":"骑车","driving":"开车","bus":"公交","subway":"地铁","train":"火车"}
WORDS={"火车":"train","高铁":"train","地铁":"subway","公交":"bus","巴士":"bus","骑自行车":"bicycling","共享单车":"bicycling","骑车":"bicycling","骑行":"bicycling","开车":"driving","驾车":"driving","自驾":"driving","打车":"driving","出租车":"driving","步行":"walking","走路":"walking","散步":"walking"}
TOKEN=re.compile("|".join(WORDS))
CAR=set("motorway motorway_link trunk trunk_link primary primary_link secondary secondary_link tertiary tertiary_link unclassified residential living_street service".split())
BIKE=CAR-{"motorway","motorway_link","trunk","trunk_link"}|{"cycleway","path","track"}
OPEN={"yes","designated","permissive"}
DENY=DONT|{"delivery","agricultural","forestry","emergency","use_sidepath"}

def annotate(text, stops):
    # Only bind words between two recognized names. A leading mode applies to
    # the first leg; no later mode is silently inherited.
    cursor=0
    at=[]
    for stop in stops:
        name=stop["name"]
        i=text.find(name,cursor)
        if i<0: return stops
        cursor=i+len(name)
        station=re.match(r"(?:公交车站|公交站点?|地铁站|火车站)",text[cursor:])
        if station and stop.get("category") in {"bus_stop","transport_station"}:
            cursor+=len(station.group())
        at.append((i,cursor))
    for i,s in enumerate(stops[:-1]):
        phrase=text[at[i][1]:at[i+1][0]]
        modes={WORDS[k] for k in TOKEN.findall(phrase)}
        if not modes and i==0:
            modes={WORDS[k] for k in TOKEN.findall(text[:at[0][0]])}
        if re.search(r"(?:不|别|没|并非)(?:坐|乘|搭|打)?(?:公交|地铁|开车|骑车|步行)",phrase):
            s["mode_to_next"]="choose"
        elif len(modes)==1: s["mode_to_next"]=modes.pop()
        elif len(modes)>1: s["mode_to_next"]="choose"
    return stops

def _access(t, mode):
    keys=("bicycle","vehicle","access") if mode=="bicycling" else ("motorcar","motor_vehicle","vehicle","access")
    for k in keys:
        if k in t: return t[k]
    return ""

def road_graph(root, mode):
    nodes={int(n.get("id")):(float(n.get("lon")),float(n.get("lat"))) for n in root.findall("node")}
    barrier=set()
    for e in root.findall("node"):
        t=tags(e)
        if not t.get("barrier"): continue
        explicit=_access(t,mode)
        if explicit in DENY or (explicit not in OPEN and t["barrier"] not in ({"cycle_barrier","bollard","entrance","cattle_grid"} if mode=="bicycling" else {"entrance","cattle_grid"})):
            barrier.add(int(e.get("id")))
    forbidden=defaultdict(set)
    only=defaultdict(set)
    invalid_ways=set()
    for r in root.findall("relation"):
        t=tags(r); exc=re.split(r"[;,\s]+",t.get("except",""))
        vehicle="bicycle" if mode=="bicycling" else "motorcar"
        if vehicle in exc or (mode=="driving" and "motor_vehicle" in exc): continue
        typ=t.get("restriction:"+vehicle,t.get("restriction:motor_vehicle",t.get("restriction","")) if mode=="driving" else t.get("restriction",""))
        if t.get("type")!="restriction" or not typ: continue
        ms=defaultdict(list)
        for m in r.findall("member"):ms[m.get("role")].append((m.get("type"),int(m.get("ref"))))
        a=[i for k,i in ms["from"] if k=="way"]; b=[i for k,i in ms["to"] if k=="way"]
        vias=[i for k,i in ms["via"] if k=="node"]
        if len(vias)!=1 or len(ms["via"])!=1:
            invalid_ways.update(a) # conservative: no unverifiable via-way turns
            continue
        if typ.startswith("no_"):
            for w in a: forbidden[(vias[0],w)].update(b)
        if typ.startswith("only_"):
            for w in a: only[(vias[0],w)].update(b)
    graph=defaultdict(list)
    for w in root.findall("way"):
        t=tags(w); kind=t.get("highway"); ident=int(w.get("id"))
        if ident in invalid_ways or t.get("area")=="yes" or _access(t,mode) in DENY: continue
        if kind not in (BIKE if mode=="bicycling" else CAR):continue
        if mode=="bicycling" and kind in {"path","track"} and t.get("bicycle") not in OPEN: continue
        one=t.get("oneway:bicycle") if mode=="bicycling" else t.get("oneway:motorcar",t.get("oneway:motor_vehicle"))
        if one is None:
            one=t.get("oneway","yes" if t.get("junction")=="roundabout" or kind in {"motorway","motorway_link"} else "no")
        if one in {"reversible","alternating"}:continue
        ns=[int(e.get("ref")) for e in w.findall("nd")]
        factor=1.0 if (mode=="driving" and kind not in {"service","living_street"} or mode=="bicycling" and kind=="cycleway") else 1.16
        for u,v in zip(ns,ns[1:]):
            if u==v or u not in nodes or v not in nodes or u in barrier or v in barrier:continue
            n=meters(nodes[u],nodes[v])
            if not n:continue
            if one!="-1": graph[u].append((v,n,n*factor,ident))
            if one not in {"yes","1","true"}:graph[v].append((u,n,n*factor,ident))
    return nodes,graph,forbidden,only

def road_path(root,mode,origin,end):
    nodes,g,no,only=root
    inbound={v for es in g.values() for v,*_ in es}
    def snap(hit,ids):
        name,(_,kind,i,loc,_)=hit
        if kind=="road": ids=ids & {node for u,es in g.items() for v,_,_,w in es if w==i for node in (u,v)}
        close=sorted((meters(nodes[v],loc),v) for v in ids)[:1]
        if not close or close[0][0]>(85 if kind=="pin" else 150):
            raise ValueError(f"「{name}」附近没有可连接的{MODES[mode]}道路")
        return close[0][1]
    a,b=snap(origin,set(g)),snap(end,inbound)
    if a==b: raise ValueError(f"两站落在同一个{MODES[mode]}路点")
    state=(a,0)
    q=[(0.0,0.0,state)]
    costs={state:0.0}
    prev={}
    while q:
        _,d,key=heapq.heappop(q)
        if costs.get(key)!=d:continue
        u,inway=key
        if u==b:
            out=[]
            while key!=state:
                prior,n,w=prev[key]
                out.append((key[0],n,w));key=prior
            return nodes,[(a,0,0),*reversed(out)]
        forbid=no.get(key,()); required=only.get(key,())
        for v,n,wgt,w in g.get(u,()):
            if w in forbid or (required and w not in required):continue
            nxt=(v,w)
            nd=d+wgt
            if nd<costs.get(nxt,float("inf")):
                costs[nxt]=nd
                prev[nxt]=(key,n,w)
                heapq.heappush(q,(nd+meters(nodes[v],nodes[b]),nd,nxt))
    raise ValueError(f"两站之间没有连通的{MODES[mode]}路线，未改用其他方式")

def station_key(name):
    return re.sub(r"(?:地铁站|公交站点?|公交车站|站)$","",name.strip()).casefold()

def extract_services(root):
    nodes={}
    for n in root.findall("node"):
        t=tags(n)
        names={t.get(k,"") for k in ("name","name:zh","name:zh-Hans","official_name","short_name")}
        if t.get("alt_name"): names.update(t["alt_name"].split(";"))
        if any(names):
            nodes[n.get("id")]=[sorted(x for x in names if x),float(n.get("lon")),float(n.get("lat"))]
    services=[]
    for r in root.findall("relation"):
        t=tags(r); mode=t.get("route")
        if mode not in ("bus","subway","train","trolleybus") or t.get("type")!="route":continue
        seq={}
        # Keep 'stop' and 'platform' sequences separate: some lines append the
        # same physical stops again as platforms, which would invent a U-turn.
        for role in ("stop","platform"):
            items=[]
            for m in r.findall("member"):
                role_tag=m.get("role","")
                if role_tag not in (role,role+"_entry_only",role+"_exit_only"):continue
                stop=nodes.get(m.get("ref")) if m.get("type")=="node" else None
                # Preserve placeholders for stops outside the supplied extract.
                items.append([*stop,role_tag] if stop else None)
            if sum(s is not None for s in items)>=2:seq[role]=items
        for items in seq.values():
            services.append(dict(mode="bus" if mode=="trolleybus" else mode,
                ref=t.get("ref",""),name=t.get("name",""),id=r.get("id"),stops=items))
    return services

def transit_leg(services,mode,origin,end):
    for name,s in (origin,end):
        if s[4] not in {"bus_stop","transport_station"}:
            raise ValueError(f"「{name}」不是地图上确认的车站；请在确认路线中插入上车站和下车站")
    def match(stop,hit):
        if not stop:return False
        name,src=hit
        return (station_key(name) and station_key(name) in {station_key(n) for n in stop[0]}
            and meters(stop[1:3],src[3])<=(110 if mode=="bus" else 280))
    options=[]
    for r in services:
        if r['mode']!=mode:continue
        seq=r['stops']
        for i,a in enumerate(seq):
            if not match(a,origin) or a[3].endswith("_exit_only"):continue
            for j in range(i+1,len(seq)):
                b=seq[j]
                if not match(b,end) or b[3].endswith("_entry_only") or any(n is None for n in seq[i:j+1]):continue
                span=list(zip(seq[i:j],seq[i+1:j+1]))
                d=sum(meters(p[1:3],q[1:3]) for p,q in span)
                if 0<d:
                    options.append((j-i,d,str(r["id"]),r,i,j))
    if not options:
        raise ValueError("离线数据中没有找到按此方向连通两站的完整线路；不会编造公交／地铁路线")
    _,d,_,r,i,j=min(options,key=lambda q:q[:3])
    return dict(kind="transit",line=r['ref'] or r['name'] or "未编号线路",osm_relation=r["id"],
        stop_count=j-i, timing_distance=d, meters=None)

def _walk_leg(root,text,pair):
    return plan_diary(text,root,matched=pair)

def _vehicle_leg(graph, mode, pair):
    nodes,trip=road_path(graph,mode,*pair)
    waypoints=[]
    dist=0
    for n,d,w in trip:
        dist+=d
        waypoints.append(dict(osm_node=n,lon=nodes[n][0],lat=nodes[n][1],m=round(dist,3),osm_way=w))
    if any(a['m']>=b['m'] for a,b in zip(waypoints,waypoints[1:])):
        raise ValueError("道路没有有效的连续距离")
    return dict(stops=[dict(name=q[0],route_node=point["osm_node"],arrival_m=point["m"])
        for q,point in zip(pair,(waypoints[0],waypoints[-1]))],waypoints=waypoints,total_m=round(dist))

VELOCITY={"walking":1.25,"bicycling":4.0,"driving":9.0,"bus":6.0,"subway":12.0,"train":20.0}

def plan_legs(root,text,hits,modes,extra=()):
    if len(modes)!=len(hits)-1 or not all(isinstance(m,str) and m in MODES for m in modes):
        raise ValueError("请在确认路线里选好每段出行方式；一段有两种方式时，请在换乘处插入一站")
    services=None
    graphs={}
    legs=[]
    for i,mode in enumerate(modes):
        pair=hits[i:i+2]
        try:
            if mode in ("bus","subway","train"):
                if services is None: services=extract_services(root)+list(extra)
                leg=transit_leg(services,mode,*pair)
            else:
                if mode=="walking":
                    plan=_walk_leg(root,text,pair)
                else:
                    if mode not in graphs: graphs[mode]=road_graph(root,mode)
                    plan=_vehicle_leg(graphs[mode],mode,pair)
                leg=dict(kind="map",meters=plan['total_m'],timing_distance=plan["waypoints"][-1]["m"],plan=plan)
                leg["buffer"]=mode=="driving" and leg["timing_distance"]>2000
            leg.update(mode=mode,start=pair[0][0],end=pair[1][0])
            legs.append(leg)
        except ValueError as e:
            raise ValueError(f"第 {i+1} 段（{pair[0][0]} → {pair[1][0]} · {MODES[mode]}）：{e}") from e
    return legs

def _staged_events(legs,hits,events):
    """Attach holds at the stop, not on a moving transit cutscene."""
    by_stop=defaultdict(list)
    for e in events:
        by_stop[e["stop_index"]].append(e)
    standing={}
    for i,es in sorted(by_stop.items()):
        if i and legs[i-1]["kind"]=="map":
            legs[i-1].setdefault("events",[]).extend({**e,"stop_index":1} for e in es)
        elif i<len(legs) and legs[i]["kind"]=="map":
            legs[i].setdefault("events",[]).extend({**e,"stop_index":0} for e in es)
        else:
            name,(_,_,node,(lon,lat),_)=hits[i]
            pose=dict(osm_node=node,lon=lon,lat=lat,m=0.0)
            stop=dict(name=name,route_node=node,arrival_m=0.0)
            standing[i]=dict(kind="map",mode="walking",hold=True,buffer=False,meters=0,start=name,end=name,
                timing_distance=0.0,plan=dict(stops=[stop],waypoints=[pose],total_m=0),events=[{**e,"stop_index":0} for e in es])
    result=[]
    for i in range(len(legs)+1):
        if i in standing:result.append(standing[i])
        if i<len(legs):result.append(legs[i])
    return result

def _stage_times(legs,duration,events):
    weights=[a["timing_distance"]/VELOCITY[a["mode"]] for a in legs]
    if not events:
        minimum=min(1.65,duration/(2*len(legs)))
        return [minimum+(duration-minimum*len(legs))*q/sum(weights) for q in weights]
    from .diary_events import apportion,event_min
    flat=[]
    for a,q in zip(legs,weights):
        if not a.get("hold"): flat.append((a,None,q,1.3 if a["kind"]=="transit" else .85))
        for e in a.get("events",[]):flat.append((a,e,e["seconds"],event_min(e)))
    tot=defaultdict(float)
    for (a,e,_,_),d in zip(flat,apportion(duration,[q[2] for q in flat],[q[3] for q in flat])):
        tot[id(a)]+=d
        if e is not None:e["play_seconds"]=d
    return [tot[id(a)] for a in legs]

def bake(text,hits,modes,city,cached,output,duration,progress, *, downloaded_region=None, require_tinyworlds=False):
    from .modes.zero_key_text import _read_osm
    from .city_pack import read_city_pack
    from .clients.osm import parse_osm_api_xml,parse_overpass
    from .buildings_overlay import augment
    from .iso_art import render
    progress("map")
    if city=="上海":
        root,_=read_city_pack(cached,text,hits)
    else:
        root=ET.fromstring(_read_osm(cached,city))
    extra=[]
    rail=cached.with_name("shanghai-transit.json")
    if city=="上海" and rail.is_file():
        extra=json.loads(rail.read_text(encoding="utf-8"))
    legs=plan_legs(root,text,hits,modes,extra)
    from .diary_events import events_for_stops
    events=events_for_stops(text,[h[0] for h in hits])
    if events: legs=_staged_events(legs,hits,events)
    durations=_stage_times(legs,duration,events)
    if any(a['kind']=="map" for a in legs):
        scene,release=augment(parse_overpass(parse_osm_api_xml(ET.tostring(root,encoding="unicode"))),city,cached.parent,map_path=cached)
    progress("render")
    o=Path(output)
    o.mkdir(parents=True,exist_ok=True)
    t=0.0
    records=[]
    global_events=[]
    for i,(a,dur) in enumerate(zip(legs,durations)):
        end=duration if i==len(legs)-1 else t+dur
        leg={k:v for k,v in a.items() if k not in {"plan","timing_distance","events"}}
        leg.update(t0=t,t1=end)
        if a['kind']=="map":
            out=o/str(i)
            out.mkdir(exist_ok=True)
            p=out/'iso.json'
            leg["scene"]=str(i)+"/iso.json"
            render(a['plan'],scene,end-t,city,p,building_release=release,
                buffer_m=50 if a['buffer'] else 0,events=a.get("events",()),locked_events=True, downloaded_region=downloaded_region,require_tinyworlds=require_tinyworlds)
            if a.get("events"):
                for e in json.loads(p.read_text(encoding="utf-8"))["events"]:
                    global_events.append({**e,"t0":e["t0"]+t,"t1":e["t1"]+t})
        records.append(leg)
        t=end
    p=o/"travel.json"
    payload=dict(kind="travel",city=city,duration=duration,legs=records)
    if global_events:payload["events"]=global_events
    p.write_text(json.dumps(payload,ensure_ascii=False),encoding="utf-8")
    return p
