"""Bounded, per-map completion of OSM water multipolygons; never modifies routing."""
import gzip
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_RELATIONS = 3
MAX_XML = 2 * 1024 * 1024
MAX_JSON = 2 * 1024 * 1024


def _root(raw):
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("不支持 XML 实体。")
    root=ET.fromstring(raw)
    if root.tag!="osm" or root.find("remark") is not None:
        raise ValueError("水面数据不完整。")
    return root


def incomplete_ids(raw):
    r=_root(raw)
    nodes={n.get("id") for n in r.iter("node")}
    # A way may be returned incomplete by some map exports.
    ways={w.get("id"):all(nd.get("ref") in nodes for nd in w.findall("nd")) for w in r.iter("way")}
    candidates=[]
    for rel in r.iter("relation"):
        tags={t.get("k"):t.get("v") for t in rel.findall("tag")}
        members=[m for m in rel.findall("member") if m.get("type")=="way"
                 and m.get("role") in ("","outer","inner")]
        ident=rel.get("id","")
        if (tags.get("type")!="multipolygon" or
                (tags.get("natural")!="water" and tags.get("waterway")!="riverbank") or
                not re.fullmatch(r"[1-9][0-9]{0,17}",ident)):
            continue
        present=sum(ways.get(m.get("ref"),False) for m in members)
        if 0<present<len(members):
            # Prioritize river surfaces and relations with stronger local evidence.
            candidates.append((tags.get("water") not in ("river","canal") and
                               tags.get("waterway")!="riverbank",-present,ident))
    return [k for _,_,k in sorted(candidates)]


def fetch_relation(ident):
    from .download_regions import AGENT
    req=urllib.request.Request(f"https://api.openstreetmap.org/api/0.6/relation/{ident}/full",
                               headers={"User-Agent":AGENT,"Accept":"application/xml"})
    with urllib.request.urlopen(req,timeout=10) as response:
        data=response.read(MAX_XML+1)
    if len(data)>MAX_XML:
        raise ValueError("水面边界超出单次下载限制。")
    return data


def _path(map_file):
    return Path(map_file).with_name(Path(map_file).name.removesuffix(".osm.gz")+".water-areas.json.gz")


def cached_water(map_file):
    try:
        with gzip.open(_path(map_file),"rt",encoding="utf-8") as f:
            raw=f.read(MAX_JSON+1)
        if len(raw)>MAX_JSON:return []
        p=json.loads(raw)
        if p.get("version")==1 and isinstance(p.get("areas"),list):
            return [f for f in p["areas"] if isinstance(f,dict) and f.get("osm_relation") and
                    isinstance(f.get("nodes"),list) and isinstance(f.get("holes"),list)]
    except (OSError,ValueError,AttributeError,EOFError):
        pass
    return []


def complete_water(map_file, raw, progress, fetch):
    from .clients.osm import parse_osm_api_xml,parse_overpass
    from .download_regions import _atomic
    original=cached_water(map_file)
    if fetch is None:return len(original)
    missing=incomplete_ids(raw)
    known={x["osm_relation"] for x in original}
    pending=[i for i in missing if i not in known][:MAX_RELATIONS]
    if not pending:return len(original)
    progress("download_water")
    new=[]
    for ident in pending:
        try:
            payload=fetch(ident)
            if not isinstance(payload,bytes) or len(payload)>MAX_XML:
                continue
            if ident in incomplete_ids(payload): continue
            out=parse_overpass(parse_osm_api_xml(payload.decode("utf-8")))
            new.extend(w for w in out["water"] if w.get("osm_relation")==ident)
        except (OSError,ValueError,ET.ParseError,TypeError,KeyError,OverflowError):
            continue
    if new:
        areas=original+new
        output=json.dumps({"version":1,"areas":areas},separators=(",",":"),allow_nan=False).encode()
        if len(output)<=MAX_JSON:
            _atomic(_path(map_file),gzip.compress(output,compresslevel=5,mtime=0))
            return len(areas)
    return len(original)
