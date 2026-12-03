"""Optional, reproducible Overture building clip for an existing downloaded region."""
import argparse
import gzip
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from baker.clients.osm import parse_osm_api_xml, parse_overpass
from baker.download_regions import MAX_XML, _atomic
import xml.etree.ElementTree as ET

RELEASE=re.compile(r"\d{4}-\d{2}-\d{2}\.\d+")
MAX_ROWS=24000


def _source(path, release, bbox):
    if path is not None:
        with path.open(encoding="utf-8") as f:
            for i,line in enumerate(f):
                if i>=MAX_ROWS: raise ValueError("输入轮廓过多，请缩小范围。")
                yield json.loads(line)
        return
    import duckdb
    with duckdb.connect(":memory:") as c:
        c.execute("LOAD httpfs; LOAD spatial; SET s3_region='us-west-2'; SET http_timeout=20; SET http_retries=1; SET threads=4")
        remote=f"s3://overturemaps-us-west-2/release/{release}/theme=buildings/type=building/*.parquet"
        w,s,e,n=bbox
        sql=("SELECT id, ST_AsGeoJSON(geometry), height, num_floors, names.primary "
             "FROM read_parquet(?, hive_partitioning=1) "
             "WHERE bbox.xmin < ? AND bbox.xmax > ? AND bbox.ymin < ? AND bbox.ymax > ? LIMIT ?")
        for ident,geo,height,floors,name in c.execute(sql,[remote,e,w,n,s,MAX_ROWS+1]).fetchall():
            yield dict(id=ident,geometry=geo,height=height,num_floors=floors,name=name)


def generate(map_file,release,source=None):
    from shapely import make_valid
    from shapely.geometry import Polygon,shape,box
    from shapely.strtree import STRtree
    with gzip.open(map_file,"rb") as f:
        xml=f.read(MAX_XML+1)
    if len(xml)>MAX_XML or b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        raise ValueError("地区文件无效或过大。")
    root=ET.fromstring(xml)
    b=root.find("bounds")
    bounds=tuple(float(b.attrib[k]) for k in ("minlon","minlat","maxlon","maxlat"))
    w,s,e,n=bounds
    if not all(map(math.isfinite,bounds)) or not (73<=w<e<=136 and 17<=s<n<=55 and e-w<=.075 and n-s<=.045):
        raise ValueError("只允许按现有小范围下载包补楼。")
    area=box(*bounds)
    original=parse_overpass(parse_osm_api_xml(xml.decode()))["buildings"]
    known=[p for row in original if len(row["nodes"])>=4 and
           (p:=make_valid(Polygon(row["nodes"],row.get("holes",[])))).area>0]
    t=STRtree(known)
    additions=[]; seen=set(); total=0
    for i,row in enumerate(_source(source,release,bounds)):
        if i>=MAX_ROWS: raise ValueError("候选轮廓过多，请缩小范围。")
        g=row.get("geometry")
        if isinstance(g,str): g=json.loads(g)
        if not g: continue
        geom=make_valid(shape(g)).intersection(area)
        pieces=list(geom.geoms) if hasattr(geom,"geoms") else [geom]
        for p in pieces:
            if p.geom_type!="Polygon" or p.area<1e-10:continue
            total+=1
            if any(p.intersection(known[int(idx)]).area>p.area*.15 for idx in t.query(p)):
                continue
            normalized=p.simplify(.000002,preserve_topology=True).normalize()
            if normalized.is_empty or normalized.wkb in seen:continue
            seen.add(normalized.wkb)
            def ring(r):return [[round(x,7),round(y,7)] for x,y in r.coords]
            h=row.get("height"); floors=row.get("num_floors")
            additions.append({"nodes":ring(normalized.exterior),"holes":[ring(r) for r in normalized.interiors],
                              "id":row["id"],"name":row.get("name") or "","source":"Overture",
                              "height_m":h if type(h) in (int,float) and 0<h<=350 else None,
                              "levels":int(floors) if type(floors) in (int,float) and 1<=floors<=100 else None})
    doc={"source":"Overture Maps Foundation","release":release,"version":1,
         "bbox":bounds,"additions":additions,"height_updates":{}}
    return doc,{"candidate_footprints":total,"new_footprints":len(additions),
                "with_height_or_floors":sum(bool(r["height_m"] or r["levels"]) for r in additions)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("map",type=Path,help="已下载地区的 pack-….osm.gz")
    p.add_argument("--release",required=True,help="Overture release yyyy-mm-dd.n")
    p.add_argument("--source-jsonl",type=Path,help="可选，同一发行版的已有 JSONL 片段")
    p.add_argument("--replace",action="store_true",help="明确允许覆盖该地区已有的补楼图层")
    a=p.parse_args()
    if not RELEASE.fullmatch(a.release) or not a.map.name.endswith(".osm.gz"):
        p.error("请使用有效发行版本和地区 .osm.gz 文件。")
    out=a.map.with_name(a.map.name.removesuffix(".osm.gz")+".overture-buildings.json.gz")
    if out.exists() and not a.replace:p.error("已有补楼图层，不覆盖；如需替换请明确加 --replace。")
    doc,stats=generate(a.map,a.release,a.source_jsonl)
    _atomic(out,gzip.compress(json.dumps(doc,separators=(",",":"),ensure_ascii=False).encode(),compresslevel=7,mtime=0))
    print(json.dumps(stats,ensure_ascii=False))


if __name__=="__main__":
    main()
