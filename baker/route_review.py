"""Offline place review. Requests carry only typed place names and OSM IDs, never authority over geometry."""
import json
import re
import sqlite3
import xml.etree.ElementTree as ET
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path

from .modes.zero_key_text import _read_osm
from .zero_key import DONT, WALKABLE, match, meters, parse_osm, tags

def _choice(name, source):
    _,kind,ident,(x,y),category=source
    return dict(name=name,kind=kind,osm=str(ident),category=category,
                lon=round(x,6),lat=round(y,6))

class PlaceIndex:
    def __init__(self, *, db=None, root=None):
        self.db,self.root=db,root
        self.names=defaultdict(list)
        if db is not None:
            for name, score, kind, ident, x,y,cat in db.execute("SELECT name,score,kind,osm,x,y,category FROM name"):
                self.names[name].append((score,kind,ident,(x,y),cat))
        else:
            self.nodes, _, self.names=parse_osm(root)

    def add_pins(self,pins):
        if not isinstance(pins,list) or len(pins)>180:
            raise ValueError("常用地点列表无效。")
        for p in pins:
            if not isinstance(p,dict): continue
            name,raw,x,y=p.get("name"),p.get("osm"),p.get("lon"),p.get("lat")
            if not (isinstance(name,str) and 2<=len(name.strip())<=36 and
                    isinstance(raw,str) and raw.isascii() and raw.isdigit() and 1<=len(raw)<=18 and
                    type(x) in (float,int) and type(y) in (float,int) and 70<x<140 and 15<y<56):
                continue
            self.names[name.strip()].append((12,"pin",int(raw),(x,y),"user_pin"))

    def preview(self, diary):
        unresolved=[]
        nearest=re.search(r"(?:离这(?:里)?最近的?|附近最近的?|最近的)\s*([^。！？；，、\n]{2,40})",diary)
        nearest_query=nearest.group(1).strip() if nearest else ""
        # Proximity intent cannot silently pick the first matching franchise.
        exact_input=diary[:nearest.start()]+"。"+diary[nearest.end():] if nearest else diary
        hits=match(exact_input,self.names,ambiguities=unresolved)
        return dict(stops=[_choice(n,s) for n,s in hits[:10]], ambiguous=unresolved,
                    truncated=len(hits)>10,nearest_query=nearest_query,
                    suggested=self.search(nearest_query) if nearest_query else [],
                    road_hint=bool(re.search(r"沿[^，。！？；、\n]{1,20}(?:路|街|道|桥|巷)|途经|经过",diary)))

    def _roads(self, query, ident=None):
        short = query.removesuffix("步行街") if len(query)>4 else query
        if self.db is not None:
            if ident is None:
                rows=self.db.execute("""SELECT osm,tag,geometry FROM feature WHERE kind='way'
                    AND (instr(json_extract(tag,'$.name'),?)>0 OR instr(json_extract(tag,'$."name:zh"'),?)>0)
                    AND json_extract(tag,'$.highway') IS NOT NULL LIMIT 800""",(short,short))
            else:
                rows=self.db.execute("SELECT osm,tag,geometry FROM feature WHERE kind='way' AND osm=?",(ident,))
            iterable=((i,json.loads(t),json.loads(g)) for i,t,g in rows)
        else:
            iterable=((int(w.get("id")),tags(w),[int(n.get("ref")) for n in w.findall("nd")])
                      for w in self.root.findall("way") if ident is None or int(w.get("id"))==ident)
        for rid,t,refs in iterable:
            kind=t.get("highway")
            if kind not in WALKABLE or t.get("foot") in DONT or (t.get("access") in DONT and t.get("foot") not in ("yes","designated","permissive")):
                continue
            names=[v for v in dict.fromkeys(t.get(k,"") for k in ("name:zh","name","name:zh-Hans")) if v]
            name=next((n for n in names if short in n),None)
            if name is None or not refs: continue
            if self.db is None:
                points=[self.nodes[r] for r in refs if r in self.nodes]
            else:
                mid=len(refs)//2
                nearest=refs[max(mid-1,0):mid+2]
                refs_info=dict((node,(x,y)) for node,x,y in self.db.execute(
                    "SELECT id,x,y FROM node WHERE id IN ("+",".join("?" for _ in nearest)+")",nearest))
                points=[refs_info[r] for r in nearest if r in refs_info]
            if not points:continue
            point=points[len(points)//2]
            yield name,(6 if kind=="pedestrian" else 3,"road",rid,point,"road")

    def search(self, query):
        q=query.casefold()
        pairs=[(n,s) for n,ss in self.names.items() if q in n.casefold() for s in ss]
        if len(q)>=2:
            pairs+=list(self._roads(query))
        pairs.sort(key=lambda it: (it[0] != query and it[0]+"步行街" != query,-it[1][0],len(it[0]),it[1][2]))
        seen=set(); unique=[]
        for name,source in pairs:
            key=(name,source[1],source[2])
            if key in seen: continue
            # Don't show near duplicates of the same landmark, but preserve independently usable road segments.
            if source[1]!="road" and any(n==name and v[1]!="road" and v[4]==source[4] and meters(v[3],source[3])<90 for n,v in unique):
                continue
            seen.add(key);unique.append((name,source))
        return [_choice(n,s) for n,s in unique[:9]]

    def select_one(self, part):
        if not isinstance(part,dict) or not isinstance(part.get("name"),str) or not 2<=len(part["name"])<=100:
            raise ValueError("地点选择无效，请返回后重新搜索。")
        raw=part.get("osm")
        if not isinstance(raw,str) or not raw.isascii() or not raw.isdigit() or len(raw)>18:
            raise ValueError("地点选择无效，请返回后重新搜索。")
        name=part["name"]; ident=int(raw); kind=part.get("kind")
        if kind=="road":
            candidate=next((s for n,s in self._roads(name,ident) if n==name),None)
        else:
            candidate=next((c for c in self.names.get(name,[]) if c[1:3]==(kind,ident)),None)
        if not candidate:
            raise ValueError(f"本地地图找不到「{name}」这项选择，请重选。")
        return name,candidate

    def select(self, stops):
        if not isinstance(stops,list) or not 2<=len(stops)<=10:
            raise ValueError("确认路线需要 2 到 10 个地点。")
        hits=[]
        for part in stops:
            name,candidate=self.select_one(part)
            if hits and hits[-1][1][1:3]==candidate[1:3]:
                raise ValueError("相邻的两个地点重复，请删除一个。")
            hits.append((name,candidate))
        return hits


@contextmanager
def open_index(path:Path):
    if path.suffix==".db":
        db=sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)
        try:
            yield PlaceIndex(db=db)
        finally:
            db.close()
    else:
        yield PlaceIndex(root=ET.fromstring(_read_osm(path)))
