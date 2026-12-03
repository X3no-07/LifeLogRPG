"""Read a local OSM city index, locate landmarks, and load only their route corridor."""
import json
import re
import sqlite3
import xml.etree.ElementTree as ET
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from .zero_key import match

def _batches(seq, n=800):
    seq=list(seq)
    for i in range(0,len(seq),n):
        chunk=seq[i:i+n]
        yield ",".join("?" for _ in chunk),chunk

def _extract(db, w, s, e, n):
    ways, relations, refs = {}, [], set()
    for kind, ident, tags, geom in db.execute(
        "SELECT kind,osm,tag,geometry FROM bounds JOIN feature USING(id) WHERE e>=? AND s<=? AND w<=? AND n>=? LIMIT 42001",
        (w,n,e,s)
    ):
        if kind=="way":
            ways[ident]=(tags,geom)
        else:
            relations.append((ident,tags,json.loads(geom)))
    if len(ways)+len(relations)>42000:
        raise ValueError("这次路线区域太大，请拆成几段日记，每段写附近的景点。")
    missing={r for _,_,m in relations for r,_ in m if r not in ways}
    for ph,args in _batches(missing):
        for ident,tags,geom in db.execute(f"SELECT osm,tag,geometry FROM feature WHERE kind='way' AND osm IN ({ph})",args):
            ways[ident]=(tags,geom)
    root=ET.Element("osm")
    def attach(el,t):
        if t:
            for k,v in json.loads(t).items():
                ET.SubElement(el,"tag",k=k,v=v)
    for ident,(t,data) in ways.items():
        obj=ET.SubElement(root,"way",id=str(ident))
        for ref in json.loads(data):
            ET.SubElement(obj,"nd",ref=str(ref))
            refs.add(ref)
        attach(obj,t)
    for ph,args in _batches(refs):
        for ident,x,y,t in db.execute(f"SELECT id,x,y,tag FROM node WHERE id IN ({ph})",args):
            attach(ET.SubElement(root,"node",id=str(ident),lon=str(x),lat=str(y)),t)
    for ident,t,members in relations:
        obj=ET.SubElement(root,"relation",id=str(ident))
        for r,role in members:
            if r in ways:
                ET.SubElement(obj,"member",type="way",ref=str(r),role=role)
        attach(obj,t)
    return root

def read_city_pack(path, diary, matched=None):
    if len(diary)>600:
        raise ValueError("日记请控制在 600 字以内。")
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)) as db:
        fragments = {
            term[i:i+length] for term in re.findall(r"[^。！？；，、,.!?;\n]+",diary)
            for i in range(len(term)) for length in range(2,min(60,len(term)-i)+1)
        }
        names=defaultdict(list)
        for ph,args in _batches(fragments):
            query=f"SELECT name,score,kind,osm,x,y,category FROM name WHERE name IN ({ph})"
            for name,score,kind,ident,x,y,cat in db.execute(query,args):
                names[name].append((score,kind,ident,(x,y),cat))
        hits=match(diary,names) if matched is None else matched
        if len(hits)<2:
            picked = "、".join(name for name,_ in hits) or "无"
            raise ValueError(f"至少写两个能在地图上认到的景点。已识别：{picked}。")
        if len(hits)>10:
            raise ValueError("一次最多回放 10 个景点，可以把日记拆成几段。")
        x,y=zip(*(hit[1][3] for hit in hits))
        if max(x)-min(x)>0.14 or max(y)-min(y)>0.14:
            raise ValueError("景点相隔太远，请拆成几段步行日记。")
        return _extract(db,min(x)-.009,min(y)-.008,max(x)+.009,max(y)+.008),hits
