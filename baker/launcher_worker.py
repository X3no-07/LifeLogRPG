"""运行桌面启动器提交的烘焙任务，任务参数与结果通过本地文件传递。"""

import json
import math
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any, Callable, Dict, Optional


class LauncherError(Exception):
    """可以直接在启动器中显示的提示。"""


def _read_request(path: Path) -> Dict[str, Any]:
    try:
        contents = path.read_text(encoding="utf-8-sig")
    finally:
        path.unlink(missing_ok=True)

    try:
        request = json.loads(contents)
    except json.JSONDecodeError:
        raise LauncherError("读取生成任务失败，请重新提交。") from None
    if not isinstance(request, dict):
        raise LauncherError("读取生成任务失败，请重新提交。")
    return request


def _map_file(request):
    city = request.get("city")
    from .regional_map import map_file
    if not isinstance(city,str) or not 1 <= len(city) <= 24:
        raise LauncherError("请选择已有离线地图的城市。")
    from .download_regions import cache_path
    cache=cache_path(request) if request.get("region_cache") else None
    cached=map_file(Path(__file__).resolve().parent.parent / "data",city,cache)
    if cached is None:
        raise LauncherError("请选择已有离线地图的城市。")
    if not cached.is_file():
        raise LauncherError(f"找不到{city}离线地图，请完整解压试玩包。")
    return cached


def _bundled_place_aliases(text, map_path, city, pins):
    """Resolve only declared bundled aliases to matching registered public-road pins."""
    if map_path.parent.name != "regions" or not isinstance(pins, list):
        return text, []
    import re
    from .regional_map import tinyworlds_region
    entry=tinyworlds_region(map_path.parent.parent, city)
    if not entry or Path(entry["map_path"]) != map_path:
        return text, []
    aliases=entry.get("example_aliases")
    if not isinstance(aliases,dict) or len(aliases)>20:
        return text, []
    # Never replace names unless the matching bundled waypoint is active.
    declared={p.get("name"):p.get("osm") for p in entry.get("example_pins",[]) if isinstance(p,dict)}
    active={p.get("name") for p in pins if isinstance(p,dict) and p.get("kind")=="pin"
            and declared.get(p.get("name")) and p.get("osm")==declared[p["name"]]}
    chosen={a:b for a,b in aliases.items() if isinstance(a,str) and 4<=len(a)<=60
            and isinstance(b,str) and b in active}
    if not chosen:
        return text, []
    expression="|".join(re.escape(a) for a in sorted(chosen,key=lambda a:(-len(a),a)))
    applied=[]
    def replace(match):
        old=match.group()
        new=chosen[old]
        if new not in applied:
            applied.append(new)
        return new
    return re.sub(expression,replace,text),applied


def _review(request):
    from .route_review import open_index
    action=request["action"]
    if action in ("pin_map","local_map","cross_pin_map"):
        from .pin_map import get_pin_map
        return get_pin_map(request.get("city"),_map_file(request),request.get("output_dir"),request)
    raw=request.get("input") if action=="preview" else request.get("query")
    limit=600 if action=="preview" else 60
    if not isinstance(raw,str) or not 1<=len(raw.strip())<=limit:
        raise LauncherError("请填写有效日记或搜索地点。")
    map_path=_map_file(request)
    pins=request.get("pins",[])
    with open_index(map_path) as index:
        index.add_pins(pins)
        if action=="preview":
            from .diary_events import route_text
            from .multimodal import annotate
            diary_route=route_text(raw.strip())
            diary_route,aliases=_bundled_place_aliases(diary_route,map_path,request["city"],pins)
            result=index.preview(diary_route)
            local=request.get("suggested_stops")
            if isinstance(local,list) and len(local)==2:
                from .route_review import _choice
                selected=index.select(local)
                expected=f"从{selected[0][0]}步行到{selected[1][0]}。"
                if diary_route.rstrip(" \t\r\n。！？，；!?,;")==expected.rstrip("。"):
                    result["stops"]=[_choice(name,source) for name,source in selected]
                    result["ambiguous"]=[]
            if aliases:
                result["bundled_aliases"]=aliases
            annotate(diary_route,result["stops"])
            return result
        return {"candidates":index.search(raw.strip())}


def _bike_plan(request):
    from .download_regions import cache_path
    from .multimodal import load_network, plan_legs, VELOCITY
    from .regional_map import tinyworlds_region
    from .route_review import open_index

    text=request.get("input")
    selected=request.get("stops")
    if not isinstance(text,str) or not 1<=len(text.strip())<=600 or not isinstance(selected,list):
        raise LauncherError("请先确认路线上的地点。")
    cached=_map_file(request)
    city=request["city"]
    cache=cache_path(request) if request.get("region_cache") else None
    region=tinyworlds_region(cached.parent.parent,city,cache) if cached.parent.name=="regions" else None
    with open_index(cached) as index:
        index.add_pins(request.get("pins",[]))
        hits=index.select(selected)
    modes=[s.get("mode_to_next","walking") for s in selected[:-1]]
    root,extra=load_network(cached,city,text,hits)
    legs=plan_legs(root,text,hits,modes,extra,bounds=region.get("bbox") if region else None)
    view=[]
    for leg in legs:
        idx=leg["original_leg"]
        if modes[idx]!="bicycling":
            continue
        meters=leg["meters"]
        view.append(dict(segment=idx+1,mode=leg["mode"],meters=meters,
                         seconds=round(leg["timing_distance"]/VELOCITY[leg["mode"]]),
                         start=leg["start"],end=leg["end"],connection=leg.get("connection","")))
    return {"stages":view}


def _bake(request: Dict[str, Any], progress: Callable[[str], None]) -> Path:
    text, duration, output = request.get("input"), request.get("duration", 30), request.get("output_dir")
    city = request.get("city")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 600:
        raise LauncherError("请写一段 600 字以内、含至少两个景点的日记。")
    if type(duration) not in (int, float) or not math.isfinite(duration) or not 5 <= duration <= 120:
        raise LauncherError("回放时长须在 5 到 120 秒之间。")
    if not isinstance(output, str) or not Path(output).is_absolute():
        raise LauncherError("无法定位回放目录，请重启应用后再试。")
    from .config import load_config
    from .core.time_scale import apply_time_scale
    from .modes.zero_key_text import ZeroKeyError, ZeroKeyTextMode
    import sqlite3

    config = load_config()
    config["bake"]["output_dir"] = output
    cached = _map_file(request)
    from .download_regions import cache_path
    from .regional_map import tinyworlds_region
    cache=cache_path(request) if request.get("region_cache") else None
    downloaded=tinyworlds_region(cached.parent.parent,city,cache) if cached.parent.name == 'regions' else None
    progress("map")
    matched=None
    if "stops" in request:
        from .route_review import open_index
        with open_index(cached) as index:
            index.add_pins(request.get("pins",[]))
            matched=index.select(request["stops"])
        modes=[s.get("mode_to_next","walking") for s in request["stops"][:-1]]
        if any(mode!="walking" for mode in modes):
            from .multimodal import bake
            try:
                return bake(text,matched,modes,city,cached,output,duration,progress,downloaded_region=downloaded,require_tinyworlds=True)
            except (OSError,ValueError) as error:
                raise LauncherError(str(error)) from None
    elif request.get("action")=="bake":
        raise LauncherError("请先确认路线上的地点。")
    generator = ZeroKeyTextMode("route", text, config, city=city,
        city_pack=cached if city == "上海" else None,
        osm_file=cached if city != "上海" else None,matched=matched)
    try:
        payload = generator.run()
    except ZeroKeyError as error:
        raise LauncherError(str(error)) from None
    except sqlite3.DatabaseError:
        raise LauncherError("上海离线地图损坏，或系统没有 SQLite 支持，请重新解压试玩包。") from None
    if not (generator._render_ctx or {}).get("osm", {}).get("roads") or len(payload.path) < 2:
        raise LauncherError("本地地图没有可回放的步行路线。请换一组景点。")
    apply_time_scale(payload, duration)
    progress("render")
    from .iso_art import render
    log_path = Path(output) / "iso.json"
    from .buildings_overlay import augment
    scene,release=augment(generator._render_ctx["osm"],city,cached.parent,map_path=cached)
    from .diary_events import events_for_stops
    from .indoor_demo import mark_wanda_lobby
    names=[s["name"] for s in generator.diary_plan["stops"]]
    events=mark_wanda_lobby(events_for_stops(text,names),text,city,names)
    render(generator.diary_plan, scene, duration, city, log_path, building_release=release, events=events, downloaded_region=downloaded,require_tinyworlds=True)
    return log_path


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def main(argv: Optional[list] = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not all(Path(path).is_absolute() for path in args):
        return 2
    request_path = Path(args[0])
    result_path = request_path.with_name("result.json")
    progress_path = request_path.with_name("progress.json")

    def progress(stage: str) -> None:
        try:
            _write_json(progress_path, {"stage": stage})
        except PermissionError:
            # Windows can briefly lock the destination while the launcher reads it.
            pass

    try:
        request = _read_request(request_path)
        with open(os.devnull, "w", encoding="utf-8") as quiet:
            with redirect_stdout(quiet), redirect_stderr(quiet):
                if request.get("action")=="download_pack":
                    from .download_regions import install
                    result={"ok":True,**install(request,progress)}
                    from .place_search import save_focus
                    save_focus(request["region_cache"], result["entry"], request.get("place_focus"))
                elif request.get("action")=="delete_pack":
                    from .download_regions import remove_pack
                    result={"ok":True,**remove_pack(request)}
                elif request.get("action")=="world_build":
                    from .download_regions import cache_path
                    from .regional_map import tinyworlds_region
                    from .world_district import build_district, write_district
                    from .world_tiles import render_tiles
                    world_dir=Path(str(request.get("world_dir","")))
                    if not world_dir.is_absolute():
                        raise LauncherError("无法定位世界目录，请重启应用后再试。")
                    source=_map_file(request)
                    city=request["city"]
                    cache=cache_path(request) if request.get("region_cache") else None
                    entry=tinyworlds_region(source.parent.parent,city,cache) if source.parent.name=="regions" else None
                    if not entry:
                        raise LauncherError("请先下载一个地区地图，再在这个街区创建世界。")
                    entry=dict(entry); entry["map_path"]=str(source)
                    try:
                        seed=int(request.get("seed",20261112))
                        half=float(request.get("half_m",750.0))
                    except (TypeError,ValueError):
                        raise LauncherError("世界参数无效，请重试。") from None
                    if not 350.0<=half<=1500.0:
                        raise LauncherError("街区范围须在 350 到 1500 米之间。")
                    progress("world_map")
                    try:
                        district=build_district(entry,source,seed=seed,home=request.get("home"),
                            half_m=half,mask_path=world_dir/"mask.png")
                    except ValueError as error:
                        raise LauncherError(str(error)) from None
                    write_district(district,world_dir)
                    try:
                        summary=render_tiles(district,entry,source,world_dir,progress)
                    except ValueError as error:
                        raise LauncherError(str(error)) from None
                    district["tiles"]["pipeline"]=summary.get("pipeline","")
                    district["tiles"]["original"]=bool(summary.get("original",False))
                    write_district(district,world_dir)
                    result={"ok":True,"world_dir":str(world_dir),"pack_id":entry["id"],"area":city,
                        "digest":district["digest"],"stats":district["stats"],
                        "tiles":summary.get("tiles",0),"pipeline":summary.get("pipeline",""),
                        "original":bool(summary.get("original",False))}
                elif request.get("action")=="place_lookup":
                    from .download_regions import cache_path
                    from .place_search import find_places
                    progress("place_lookup")
                    result={"ok":True,**find_places(request.get("query"),cache_path(request),
                        request.get("search_region",""),request.get("search_center"))}
                elif request.get("action")=="local_places":
                    from .place_search import local_places, region_for_map
                    from .route_review import open_index
                    progress("local_places")
                    source=_map_file(request)
                    with open_index(source) as index:
                        result={"ok":True,**local_places(index,source,whole_index=True),
                                "search_region":region_for_map(index,source)}
                    result["city"]=request["city"]
                elif request.get("action")=="bike_plan":
                    progress("map")
                    result={"ok":True,**_bike_plan(request)}
                elif request.get("action")=="cross_search":
                    from .cross_region import search
                    progress("local_places")
                    result={"ok":True,**search(request)}
                elif request.get("action")=="cross_bake":
                    from .cross_region import bake
                    log_path=bake(request,progress)
                    result={"ok":True,"log_path":str(log_path)}
                elif request.get("action") in ("preview","search","pin_map","local_map","cross_pin_map"):
                    result={"ok":True,**_review(request)}
                else:
                    log_path = _bake(request, progress)
                    result = {"ok": True, "message": "路线已生成，可以回放。", "log_path": str(log_path)}
    except (LauncherError, ValueError) as error:
        result = {"ok": False, "message": str(error), "log_path": ""}
    except ImportError:
        result = {"ok": False, "message": "缺少地图生成组件，请重新解压应用。", "log_path": ""}
    except Exception:
        result = {"ok": False, "message": "路线生成失败。请检查本地地图数据和日记后重试。", "log_path": ""}

    _write_json(result_path, result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
