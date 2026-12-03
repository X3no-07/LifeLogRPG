"""Apply a prebaked Overture clip to map art, never to foot routing or geocoding."""
import gzip
import json
from pathlib import Path

def footprint_key(coords):
    return ";".join(f"{x:.7f},{y:.7f}" for x,y in coords)

def augment(osm, city, data_dir, *, map_path=None):
    # A regional data file can opt in using its sibling `<id>.overture-buildings.json.gz`.
    # Only the active map's exact filename is considered; never reuse a nearby city's data.
    if map_path is not None and Path(map_path).name.endswith(".osm.gz"):
        selected = Path(map_path)
        path = selected.with_name(selected.name.removesuffix(".osm.gz") + ".overture-buildings.json.gz")
        if not path.is_file() and city == "济宁" and selected.name == "jining.osm.gz":
            path = Path(data_dir) / "jining-overture-buildings.json.gz"
    elif city == "济宁":
        path = Path(data_dir) / "jining-overture-buildings.json.gz"
    else:
        return osm, ""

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
                record["floors_known"]=True
            record["height_source"]=att.get("height_source","Overture")
            buildings.append(record)
        for record in data["additions"]:
            b=dict(record)
            b["floors_known"]=bool(b.get("levels"))
            if not b.get("levels"): b["levels"]=1
            buildings.append(b)
        return {**osm,"buildings":buildings,"height_layer":str(data.get("estimated_height_layer",""))},str(data["release"])
    except (OSError,ValueError,KeyError,TypeError):
        return osm,""
