"""Resolve a named, locally installed regional route pack."""
import json
import re
from pathlib import Path

BUILT_INS = {"上海":"shanghai.db","杭州":"westlake.osm.gz","济宁":"jining.osm.gz"}


def map_file(data, city):
    if city in BUILT_INS:
        return data / BUILT_INS[city]
    registry=data / "regions.json"
    try:
        if not registry.is_file() or registry.stat().st_size > 65536:
            return None
        entries=json.loads(registry.read_text(encoding="utf-8-sig")).get("regions",[])
        for entry in entries:
            ident=entry.get("id","")
            if entry.get("city")==city and re.fullmatch(r"[a-z][a-z0-9-]{0,38}",ident):
                return data / "regions" / (ident+".osm.gz")
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    return None
