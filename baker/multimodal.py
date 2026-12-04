"""Offline, segment-specific routing and replay staging. No timetable or live traffic."""
import heapq
import json
import math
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

def _in_bounds(p,bounds):
    return not bounds or bounds[0]<=p[0]<=bounds[2] and bounds[1]<=p[1]<=bounds[3]


def road_graph(root, mode, bounds=None):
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
        access=_access(t,mode)
        if ident in invalid_ways or t.get("area")=="yes" or access in DENY or (mode=="bicycling" and access=="dismount"):continue
        conditional=(("bicycle","vehicle","access","oneway:bicycle","oneway") if mode=="bicycling" else
                     ("motorcar","motor_vehicle","vehicle","access","oneway:motorcar","oneway:motor_vehicle","oneway"))
        if any(t.get(k+":conditional") for k in conditional):continue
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
            if not _in_bounds(nodes[u],bounds) or not _in_bounds(nodes[v],bounds):continue
            n=meters(nodes[u],nodes[v])
            if not n:continue
            if one!="-1": graph[u].append((v,n,n*factor,ident))
            if one not in {"yes","1","true"}:graph[v].append((u,n,n*factor,ident))
    return nodes,graph,forbidden,only

def _vehicle_path(graph, starts, ends, *, connector_factor=None):
    """Search legal (junction, incoming way) states with multiple approaches."""
    nodes,g,no,only=graph
    q=[]; costs={}; prev={}; origins={}; driven={}
    for node,penalty in starts.items():
        state=(node,0); item=(penalty,0)
        costs[state]=item; origins[state]=node; driven[state]=0.0
        heapq.heappush(q,(penalty,0,state))
    best=None
    while q:
        dist,steps,key=heapq.heappop(q)
        if costs.get(key)!=(dist,steps): continue
        if best is not None and dist>best[0]: break
        u,inway=key
        if inway and u in ends and u!=origins[key]:
            valid=connector_factor is None or (driven[key]>=15 and
                driven[key]>=(starts[origins[key]]+ends[u])/connector_factor)
            if valid:
                candidate=(dist+ends[u],steps,key)
                if best is None or candidate<best: best=candidate
        disabled=no.get(key,()); enabled=only.get(key,())
        for v,n,wgt,w in g.get(u,()):
            if w in disabled or (enabled and w not in enabled):continue
            nxt=(v,w); item=(dist+wgt,steps+1)
            if item<costs.get(nxt,(math.inf,0)):
                costs[nxt]=item; origins[nxt]=origins[key]; driven[nxt]=driven[key]+n
                prev[nxt]=(key,n,w)
                heapq.heappush(q,(*item,nxt))
    if best is None: return None
    _,_,key=best
    out=[]
    while key in prev:
        prior,n,w=prev[key]
        out.append((key[0],n,w)); key=prior
    return [(key[0],0,0),*reversed(out)]


def road_path(graph,mode,origin,end):
    nodes,g,_,_=graph
    inbound={v for es in g.values() for v,*_ in es}
    def snap(hit,ids):
        name,(_,kind,i,loc,_)=hit
        if kind=="road":
            ids=ids & {node for u,es in g.items() for v,_,_,w in es if w==i for node in (u,v)}
        close=sorted((meters(nodes[v],loc),v) for v in ids)
        nearby={v:d*3 for d,v in close[:16] if d<=(85 if kind=="pin" else 150)}
        if not nearby:
            raise ValueError(f"「{name}」附近没有可连接的{MODES[mode]}道路")
        return nearby
    a,b=snap(origin,set(g)),snap(end,inbound)
    direct=_vehicle_path(graph,{next(iter(a)):0},{next(iter(b)):0})
    if direct: return nodes,direct
    alternative=_vehicle_path(graph,a,b)
    if alternative: return nodes,alternative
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

def _plan_from_trip(nodes, trip, names):
    waypoints=[]; dist=0
    for n,d,w in trip:
        dist+=d
        waypoints.append(dict(osm_node=n,lon=nodes[n][0],lat=nodes[n][1],m=round(dist,3),osm_way=w))
    if len(waypoints)<2 or any(a['m']>=b['m'] for a,b in zip(waypoints,waypoints[1:])):
        raise ValueError("道路没有有效的连续距离")
    return dict(stops=[dict(name=name,route_node=point["osm_node"],arrival_m=point["m"])
        for name,point in zip(names,(waypoints[0],waypoints[-1]))],waypoints=waypoints,total_m=round(dist))


def _transfer_graph(root,walking,mode):
    # Keep only real pedestrian edges; constrained or uncertain access and
    # one-way foot paths must not become shortcut connectors.
    usable={}
    for way in root.findall("way"):
        t=tags(way); w=int(way.get("id"))
        conditionals={k for k in t if k.endswith(":conditional")}
        if conditionals.intersection(("access:conditional","foot:conditional","oneway:foot:conditional")):
            continue
        if mode=="bicycling" and (t.get("bicycle") in DENY or "bicycle:conditional" in conditionals
                or t.get("highway")=="steps" and t.get("ramp:bicycle") not in OPEN):
            continue
        if t.get("foot") in DENY or (t.get("access") in DENY and t.get("foot") not in OPEN):
            continue
        one=t.get("oneway:foot","no")
        if one in {"alternating","reversible"}: continue
        refs=[int(e.get("ref")) for e in way.findall("nd")]
        usable[w]=({(u,v) for u,v in zip(refs,refs[1:])} if one in {"yes","1","true"} else
                   {(v,u) for u,v in zip(refs,refs[1:])} if one=="-1" else None)
    blocked=set()
    for n in root.findall("node"):
        t=tags(n)
        barrier=t.get("barrier")
        if not barrier: continue
        if (t.get("locked")=="yes" or t.get("foot") in DENY or t.get("foot:conditional") or
                t.get("access:conditional") or
                mode=="bicycling" and (t.get("bicycle") in DENY or t.get("bicycle:conditional") or
                barrier in {"stile","turnstile","kissing_gate"} and t.get("bicycle") not in OPEN)):
            blocked.add(int(n.get("id")))
    result=defaultdict(dict);reverse=defaultdict(dict)
    for u,edges in walking.items():
        if u in blocked:continue
        for v,(_,dist,w) in edges.items():
            if v in blocked or w not in usable or (usable[w] is not None and (u,v) not in usable[w]):continue
            result[u][v]=(dist,w);reverse[v][u]=(dist,w)
    return result,reverse


def _walk_anchor(root,nodes,walking,hit,vehicle,road_nodes):
    name,(_,kind,i,loc,_)=hit
    ids=set(walking)
    if kind=="road":
        ids=road_nodes.get(i,set())
    if kind=="node" and i in nodes and meters(nodes[i],loc)<2:
        # An actual named road/access node is a better anchor than its neighbor
        # on the far side of a barrier. Do not snap inaccessible network nodes.
        if i in ids or i in vehicle:return i
        vehicle_node=root.find(f"node[@id='{i}']")
        if vehicle_node is not None:
            t=tags(vehicle_node)
            if t.get("foot") in DENY or t.get("access") in DENY and t.get("foot") not in OPEN:
                raise ValueError(f"「{name}」没有可通行的入口")
    ids=ids if kind=="road" else ids | vehicle
    if not ids: raise ValueError(f"「{name}」附近没有可连接的道路")
    nearest=min(ids,key=lambda n:(meters(nodes[n],loc),n))
    if meters(nodes[nearest],loc)>(85 if kind=="pin" else 150):
        raise ValueError(f"「{name}」离可通行路网太远，请核对地点入口或扩大地图范围")
    return nearest


def _walk_reach(graph,origin,limit):
    dist={origin:0.0}; prev={}; q=[(0.0,origin)]
    while q:
        d,u=heapq.heappop(q)
        if d!=dist[u]:continue
        for v,(step,w) in graph.get(u,{}).items():
            nd=d+step
            if nd<=limit and nd<dist.get(v,math.inf):
                dist[v]=nd;prev[v]=(u,step,w);heapq.heappush(q,(nd,v))
    return dist,prev


def _end_connector(prev,anchor,approach,reverse=False):
    chain=[]; n=approach
    while n!=anchor:
        u,d,w=prev[n]
        chain.append((n,d,w));n=u
    if not reverse:return [(anchor,0,0),*reversed(chain)]
    return [(approach,0,0),*((chain[i+1][0] if i+1<len(chain) else anchor,d,w)
                            for i,(_,d,w) in enumerate(chain))]


def _vehicle_stages(root,graph,walking,mode,pair):
    nodes,g,_,_=graph
    vehicle=set(g)|{v for es in g.values() for v,*_ in es}
    road_nodes=defaultdict(set)
    wanted={p[1][2] for p in pair if p[1][1]=="road"}
    if wanted:
        for u,edges in walking.items():
            for v,(_,_,w) in edges.items():
                if w in wanted:road_nodes[w].update((u,v))
        for u,edges in g.items():
            for v,_,_,w in edges:
                if w in wanted:road_nodes[w].update((u,v))
    a,b=(_walk_anchor(root,nodes,walking,p,vehicle,road_nodes) for p in pair)
    if a==b:raise ValueError("起终点对应同一个道路入口，请重新选择不同点位")
    direct=_vehicle_path(graph,{a:0},{b:0})
    if direct:
        return [(mode,_plan_from_trip(nodes,direct,[p[0] for p in pair]))]
    if mode=="bicycling":
        return _bike_alternative(root,graph,walking,pair,a,b,vehicle)
    forward,backward=_transfer_graph(root,walking,mode)
    departures,prefix=_walk_reach(forward,a,240)
    arrivals,suffix=_walk_reach(backward,b,240)
    # Don't place a walking transfer directly on a motorway or its ramp.
    safe_ways={int(w.get("id")) for w in root.findall("way")
               if tags(w).get("highway") not in {"motorway","motorway_link","trunk","trunk_link"}}
    transfer={q for u,edges in g.items() for v,_,_,w in edges if w in safe_ways for q in (u,v)}
    factor=VELOCITY[mode]/VELOCITY["walking"]
    start_choices={i:d*factor for i,d in departures.items() if i in g and (i==a or i in transfer)}
    end_choices={i:d*factor for i,d in arrivals.items() if i in vehicle and (i==b or i in transfer)}
    chain=_vehicle_path(graph,start_choices,end_choices,connector_factor=factor)
    if not chain:
        raise ValueError(f"找不到能到达目的地的{MODES[mode]}道路与可用的短途接驳。请扩大地图范围或改选出行方式")
    return _transfer_stages(nodes,pair,mode,a,b,chain,prefix,suffix,"步行接驳")


def _transfer_stages(nodes,pair,mode,a,b,chain,prefix,suffix,note):
    leave,arrive=chain[0][0],chain[-1][0]
    begin=pair[0][0]; end=pair[1][0]
    stages=[]
    if leave!=a:
        mark=f"骑行起点（{note}）" if mode=="bicycling" else f"上车点（{note}）"
        stages.append(("walking",_plan_from_trip(nodes,_end_connector(prefix,a,leave),[begin,mark]) | {"connection":note}))
        begin=mark
    arrive_mark=(f"骑行终点（{note}）" if mode=="bicycling" else f"下车点（{note}）") if arrive!=b else end
    stages.append((mode,_plan_from_trip(nodes,chain,[begin,arrive_mark])))
    if arrive!=b:
        stages.append(("walking",_plan_from_trip(nodes,_end_connector(suffix,b,arrive,True),[arrive_mark,end]) | {"connection":note}))
    return stages


def _bike_alternative(root,graph,walking,pair,a,b,vehicle):
    nodes,g,_,_=graph
    foot,back_foot=_transfer_graph(root,walking,"walking")
    # A bounded pack limits the graph; the full walk is also our time baseline.
    walk_dist,walk_prev=_walk_reach(foot,a,math.inf)
    best_walk=walk_dist.get(b)
    walk_seconds=best_walk/VELOCITY["walking"] if best_walk is not None else math.inf
    cap=min(best_walk or 2200,4500)
    factor=VELOCITY["bicycling"]/VELOCITY["walking"]
    candidates=[]
    for push in (True,False):
        forward,backward=_transfer_graph(root,walking,"bicycling") if push else (foot,back_foot)
        departures,prefix=_walk_reach(forward,a,cap)
        arrivals,suffix=_walk_reach(backward,b,cap)
        starts={i:d*factor for i,d in departures.items() if i in g}
        ends={i:d*factor for i,d in arrivals.items() if i in vehicle}
        chain=_vehicle_path(graph,starts,ends)
        if not chain:
            continue
        cycling=sum(row[1] for row in chain)
        if cycling<75:
            continue
        walk=departures[chain[0][0]]+arrivals[chain[-1][0]]
        # No assumption that a shared/rental bike is actually available.
        # A pedestrian-only connector is allowed only as a separately labeled
        # walking stage, with bike pickup/leave implied at the transition.
        seconds=cycling/VELOCITY["bicycling"]+walk/VELOCITY["walking"]+(0 if push else 45)
        if best_walk is not None and (walk_seconds-seconds<45 or seconds>walk_seconds*.85):
            continue
        candidates.append((seconds,not push,chain,prefix,suffix))
    if candidates:
        _,walk_only,chain,prefix,suffix=min(candidates,key=lambda c:c[:2])
        return _transfer_stages(nodes,pair,"bicycling",a,b,chain,prefix,suffix,
                                "步行接驳" if walk_only else "推行接驳")
    if best_walk is not None:
        return [("walking",_plan_from_trip(nodes,_end_connector(walk_prev,a,b),
                   [p[0] for p in pair]) | {"connection":"全程步行建议"})]
    raise ValueError("找不到能连通的骑行、步行或接驳路线。请扩大地图范围或重新选点")


VELOCITY={"walking":1.25,"bicycling":4.0,"driving":9.0,"bus":6.0,"subway":12.0,"train":20.0}

def plan_legs(root,text,hits,modes,extra=(),*,bounds=None):
    if len(modes)!=len(hits)-1 or not all(isinstance(m,str) and m in MODES for m in modes):
        raise ValueError("请在确认路线里选好每段出行方式；一段有两种方式时，请在换乘处插入一站")
    services=None
    graphs={}; walking=None; legs=[]
    for i,mode in enumerate(modes):
        pair=hits[i:i+2]
        try:
            if mode in ("bus","subway","train"):
                if services is None: services=extract_services(root)+list(extra)
                leg=transit_leg(services,mode,*pair)
                leg.update(mode=mode,start=pair[0][0],end=pair[1][0],original_leg=i)
                legs.append(leg)
                continue
            if mode=="walking":
                stages=[(mode,_walk_leg(root,text,pair))]
            else:
                if mode not in graphs: graphs[mode]=road_graph(root,mode,bounds)
                if walking is None:
                    coords,walking,_=parse_osm(root)
                    if bounds:
                        inside={n for n,p in coords.items() if _in_bounds(p,bounds)}
                        # APIs can include dependencies just outside the downloaded
                        # box, but a reroute must be drawable inside the map.
                        walking={n:{v:e for v,e in edges.items() if v in inside}
                                 for n,edges in walking.items() if n in inside}
                        walking={n:edges for n,edges in walking.items() if edges}
                stages=_vehicle_stages(root,graphs[mode],walking,mode,pair)
            for actual,plan in stages:
                distance=plan["waypoints"][-1]["m"]
                leg=dict(kind="map",meters=plan['total_m'],timing_distance=distance,plan=plan,
                         buffer=actual=="driving" and distance>2000,mode=actual,
                         start=plan["stops"][0]["name"],end=plan["stops"][-1]["name"],original_leg=i)
                if actual=="walking" and mode!="walking":
                    leg["connection"]=plan["connection"]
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
        prior=[idx for idx,leg in enumerate(legs) if leg.get("original_leg",idx)==i-1]
        following=[idx for idx,leg in enumerate(legs) if leg.get("original_leg",idx)==i]
        if prior and legs[prior[-1]]["kind"]=="map":
            legs[prior[-1]].setdefault("events",[]).extend({**e,"stop_index":1} for e in es)
        elif following and legs[following[0]]["kind"]=="map":
            legs[following[0]].setdefault("events",[]).extend({**e,"stop_index":0} for e in es)
        else:
            name,(_,_,node,(lon,lat),_)=hits[i]
            pose=dict(osm_node=node,lon=lon,lat=lat,m=0.0)
            stop=dict(name=name,route_node=node,arrival_m=0.0)
            boundary=following[0] if following else len(legs)
            standing[boundary]=dict(kind="map",mode="walking",hold=True,buffer=False,meters=0,start=name,end=name,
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

def load_network(cached,city,text,hits):
    from .modes.zero_key_text import _read_osm
    from .city_pack import read_city_pack
    if city=="上海":
        root,_=read_city_pack(cached,text,hits)
    else:
        root=ET.fromstring(_read_osm(cached,city))
    extra=[]
    rail=cached.with_name("shanghai-transit.json")
    if city=="上海" and rail.is_file():
        extra=json.loads(rail.read_text(encoding="utf-8"))
    return root,extra


def bake(text,hits,modes,city,cached,output,duration,progress, *, downloaded_region=None, require_tinyworlds=False):
    from .clients.osm import parse_osm_api_xml,parse_overpass
    from .buildings_overlay import augment
    from .iso_art import render
    progress("map")
    root,extra=load_network(cached,city,text,hits)
    legs=plan_legs(root,text,hits,modes,extra,bounds=downloaded_region.get("bbox") if downloaded_region else None)
    from .diary_events import events_for_stops
    events=events_for_stops(text,[h[0] for h in hits])
    if events: legs=_staged_events(legs,hits,events)
    from .transit_timing import schedule
    legs,duration,durations=schedule(legs,hits,duration,events,_stage_times)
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
        leg={k:v for k,v in a.items() if k not in {"plan","timing_distance","events","original_leg"}}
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
