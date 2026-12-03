"""Resolve a named, locally installed regional route pack."""
import json
import re
from pathlib import Path

BUILT_INS = {"上海":"shanghai.db","杭州":"westlake.osm.gz","济宁":"jining.osm.gz"}


def downloaded_entry(cache,city):
    if cache is None:return None
    from .download_regions import _catalog
    try:
        for entry in _catalog(cache):
            ident=entry.get("id","")
            if entry.get("city")==city and isinstance(ident,str) and re.fullmatch(r"pack-[a-f0-9]{14}",ident):
                p=cache/"regions"/(ident+".osm.gz")
                if p.is_file() and not p.is_symlink():
                    return {**entry,"map_path":str(p)}
    except (OSError,ValueError,TypeError):
        pass
    return None


def map_file(data, city, cache=None):
    if city in BUILT_INS:
        return data / BUILT_INS[city]
    downloaded=downloaded_entry(cache,city)
    if downloaded:return Path(downloaded["map_path"])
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


def tinyworlds_region(data, city, cache=None):
    """Allow shipped OSM examples to use the same renderer as downloaded packs."""
    entry = downloaded_entry(cache, city)
    if entry:
        return entry
    from .download_regions import _catalog
    try:
        for bundled in _catalog(data):
            ident = bundled.get("id", "")
            if (bundled.get("city") == city and bundled.get("renderer") == "tinyworlds"
                    and isinstance(ident, str) and re.fullmatch(r"[a-z][a-z0-9-]{0,38}", ident)):
                source = data / "regions" / (ident + ".osm.gz")
                if source.is_file() and not source.is_symlink():
                    return {**bundled, "map_path": str(source)}
    except (OSError, ValueError, TypeError):
        pass
    return None
