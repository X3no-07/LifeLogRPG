"""Apply a prebaked Overture clip to map art, never to foot routing or geocoding."""
import gzip
import json
from pathlib import Path

def footprint_key(coords):
    return ";".join(f"{x:.7f},{y:.7f}" for x,y in coords)

def augment(osm,city,data_dir):
    if city!="济宁":
        return osm,""
    path=Path(data_dir)/"jining-overture-buildings.json.gz"
    if not path.is_file():
        return osm,""
    try:
        with gzip.open(path,"rt",encoding="utf-8") as f:
            data=json.load(f)
        if data.get("version")!=1 or not isinstance(data["additions"],list) or not isinstance(data["height_updates"],dict):
            return osm,""
        upgrades=data["height_updates"]
        buildings=[]
        for b in osm.get("buildings",[]):
            att=upgrades.get(footprint_key(b["nodes"]))
            if not att:
                buildings.append(b)
                continue
            record=dict(b)
            if att.get("height_m"):
                record["height_m"]=att["height_m"]
            if att.get("levels"):
                record["levels"]=att["levels"]
            record["height_source"]=att.get("height_source","Overture")
            buildings.append(record)
        for record in data["additions"]:
            b=dict(record)
            if not b.get("levels"): b["levels"]=1
            buildings.append(b)
        return {**osm,"buildings":buildings,"height_layer":str(data.get("estimated_height_layer",""))},str(data["release"])
    except (OSError,ValueError,KeyError,TypeError):
        return osm,""
