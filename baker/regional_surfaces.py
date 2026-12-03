"""Paint mapped surfaces using regional styles without changing OSM routing."""
import xml.etree.ElementTree as ET

LANDUSE={"residential":"housing","commercial":"shopfront","retail":"shopfront",
         "construction":"construction","industrial":"industrial","grass":"lawn",
         "meadow":"meadow","forest":"forest","cemetery":"cemetery","recreation_ground":"park"}
NATURAL={"wood":"forest","scrub":"scrub","grassland":"meadow","wetland":"wetland","sand":"sand"}
SPORT={"soccer":"pitch","basketball":"court","tennis":"court_green","athletics":"athletics"}
LEISURE={"park":"park","garden":"garden","playground":"playground","track":"athletics"}
CAMPUS={"school","university","college","hospital","kindergarten"}


def mapped_surfaces(root):
    if isinstance(root,(str,bytes)):
        root=ET.fromstring(root)
    nodes={}
    for node in root.iter("node"):
        x,y,node_id=node.get("lon"),node.get("lat"),node.get("id")
        if x is not None and y is not None and node_id is not None:
            nodes[node_id]=[float(x),float(y)]
    result=[]
    for w in root.iter("way"):
        t={tag.get("k"):tag.get("v","") for tag in w.findall("tag")}
        kind=LANDUSE.get(t.get("landuse")) or NATURAL.get(t.get("natural")) or LEISURE.get(t.get("leisure"))
        if t.get("leisure") in {"pitch","track"}:
            kind=SPORT.get(t.get("sport"), kind or "pitch")
        elif t.get("amenity") in CAMPUS:
            kind="campus"
        elif t.get("amenity")=="parking":
            kind="parking"
        elif t.get("highway")=="pedestrian" and t.get("area")!="no":
            kind="plaza"
        if not kind:continue
        refs=[r.get("ref") for r in w.findall("nd")]
        if len(refs)<4 or refs[0]!=refs[-1] or len(refs)>2400 or any(r not in nodes for r in refs):
            continue
        result.append({"kind":kind,"nodes":[nodes[r] for r in refs]})
        if len(result)>=3500:break
    return result
