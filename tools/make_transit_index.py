"""Import named ordered stops from an OSM PBF extract (build time only)."""
import json,sys,xml.etree.ElementTree as E
from pathlib import Path
import osmium
from baker.multimodal import extract_services
root=E.Element("osm")
wanted=set()
class Relations(osmium.SimpleHandler):
    def relation(self,r):
        if r.tags.get("type")!="route" or r.tags.get("route") not in {"bus","subway","train","trolleybus"}: return
        e=E.SubElement(root,"relation",id=str(r.id))
        for k in ("type","route","ref","name"):
            if r.tags.get(k):E.SubElement(e,"tag",k=k,v=r.tags[k])
        for m in r.members:
            if m.role.startswith(("stop","platform")):
                E.SubElement(e,"member",role=m.role,ref=str(m.ref),type="node" if m.type=="n" else "way")
                if m.type=="n": wanted.add(m.ref)
class Stops(osmium.SimpleHandler):
    def node(self,n):
        if n.id not in wanted or not n.location.valid(): return
        keys=("name","name:zh","name:zh-Hans","official_name","short_name","alt_name")
        if not any(n.tags.get(k) for k in keys):return
        e=E.SubElement(root,"node",id=str(n.id),lon=str(n.location.lon),lat=str(n.location.lat))
        for k in keys:
            if n.tags.get(k): E.SubElement(e,"tag",k=k,v=n.tags[k])
Relations().apply_file(sys.argv[1])
Stops().apply_file(sys.argv[1])
rs=extract_services(root)
Path(sys.argv[2]).write_text(json.dumps(rs,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
print(len(rs),"ordered stop sequences")
