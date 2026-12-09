"""Install the reproducible two-campus sample from licensed Jining runtime data."""
import argparse
import gzip
import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

PACK_ID = "jining-schools"
EXAMPLE = "从总校附近太白路步行到红星校区附近府河西街。"
# Known public OSM road junctions for this demo, not school gates.
PINS = [
    {"name":"总校附近太白路","lon":116.5874659,"lat":35.4075172,"osm":"30120261203001"},
    {"name":"红星校区附近府河西街","lon":116.5868141,"lat":35.4165801,"osm":"30120261203002"},
]

def install(data):
    data=Path(data)
    base=data/"jining.osm.gz"
    overlay=data/"jining-overture-buildings.json.gz"
    with gzip.open(base,"rb") as file:
        root=ET.parse(file).getroot()
    bounds=root.find("bounds")
    bbox=[float(bounds.get(key)) for key in ("minlon","minlat","maxlon","maxlat")]
    with gzip.open(overlay,"rt",encoding="utf-8") as file:
        layer=json.load(file)
    if layer.get("version")!=1 or not layer.get("additions") or not layer.get("estimated_height_layer"):
        raise ValueError("A licensed Overture clip with CNBH height supplement is required.")
    if any(not (bbox[0]<p["lon"]<bbox[2] and bbox[1]<p["lat"]<bbox[3]) for p in PINS):
        raise ValueError("OSM file does not cover the two-campus demo.")
    maps=data/"regions"
    maps.mkdir(exist_ok=True)
    shutil.copyfile(base,maps/f"{PACK_ID}.osm.gz")
    shutil.copyfile(overlay,maps/f"{PACK_ID}.overture-buildings.json.gz")
    registry=data/"regions.json"
    content=json.loads(registry.read_text(encoding="utf-8-sig")) if registry.is_file() else {"regions":[]}
    entry={"city":"济宁两校区","id":PACK_ID,"title":"济宁两校区 · 建筑补全",
           "renderer":"tinyworlds","bbox":bbox,"example":EXAMPLE,"example_pins":PINS}
    content["regions"]=[x for x in content["regions"] if x.get("id")!=PACK_ID]+[entry]
    registry.write_text(json.dumps(content,ensure_ascii=False),encoding="utf-8")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data",type=Path,help="portable runtime/data directory")
    install(parser.parse_args().data)
