"""Render the district's fixed-scale tile grid with the Tinyworlds renderer.

Exploration needs a fixed origin, a fixed scale and cached blocks instead of a
window framed around one diary route. One Node process builds the scene once
and paints every tile window, so a district costs one scene build.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from .westlake_art import _map_point

TILE_TIMEOUT_SECONDS = 600


def _node_executable(root: Path) -> Path | None:
    override = os.environ.get("LIFELOG_NODE")
    if override and Path(override).is_file():
        return Path(override)
    bundled = root / "node" / "node.exe"
    if bundled.is_file():
        return bundled
    found = shutil.which("node")
    return Path(found) if found else None


def _scene_sources(entry: dict, map_path: Path):
    """The same scene data the diary replay uses for a downloaded pack."""
    from .buildings_overlay import augment
    from .clients.osm import parse_osm_api_xml, parse_overpass
    from .modes.zero_key_text import _read_osm

    xml = _read_osm(Path(map_path))
    osm = parse_overpass(parse_osm_api_xml(xml))
    osm, release = augment(osm, entry.get("city", ""), Path(map_path).parent, map_path=Path(map_path))
    return xml, osm, release


def _original_layers(xml, osm, bounds):
    from .original_streets import convert

    counts: dict = {}
    layers, _ = convert(xml, dict(zip(("west", "south", "east", "north"), bounds)),
                        scene_data=osm, supplemental_surfaces=[], height_counts=counts)
    return layers, counts


def _upstream_features(osm, xml):
    from .desktop_tinyworlds import local_features

    features = local_features(osm, xml)
    features.setdefault("surfaces", [])
    return features


def _cover_mask(tile, bounds, geo) -> Image.Image:
    """Alpha for the part of a tile that lies inside the downloaded pack."""
    west, south, east, north = bounds
    corners = [(west, south), (east, south), (east, north), (west, north)]
    points = []
    for lon, lat in corners:
        x, y = _map_point(lon, lat, geo)
        points.append((x - tile["x0"], y - tile["y0"]))
    mask = Image.new("L", (tile["w"], tile["h"]), 0)
    ImageDraw.Draw(mask).polygon(points, fill=255)
    return mask


def render_tiles(district: dict, entry: dict, map_path: Path, folder: Path,
                 progress=None, prefer_original: bool = True) -> dict:
    """Render every tile of `district` into `folder/tiles/` and mark them rendered."""
    root = Path(__file__).resolve().parent.parent
    node = _node_executable(root)
    script = root / "runtime_tinyworlds" / "build_region.mjs"
    if node is None or not script.is_file():
        raise ValueError("Tinyworlds 渲染组件不全。请完整解压新的 Windows 试玩包。")
    bounds = entry.get("bbox")
    if not isinstance(bounds, list) or len(bounds) != 4:
        raise ValueError("地区地图没有有效边界，请重新下载。")
    geo = district["geo"]
    tiles = district["tiles"]["items"]
    if progress:
        progress("world_scene")
    xml, osm, release = _scene_sources(entry, map_path)

    job = {"bounds": bounds, "geo": geo, "tiles": tiles, "framing": "explore",
           "water": [], "green": [], "roads": [], "buildings": [], "trees": [], "piers": []}
    original = None
    if prefer_original:
        try:
            layers, counts = _original_layers(xml, osm, bounds)
            original = (layers, counts)
        except (OSError, ValueError, KeyError, TypeError, ImportError):
            original = None
    if original is not None:
        job["original_layers"] = original[0]
        job["height_counts"] = original[1]
    else:
        job.update(_upstream_features(osm, xml))

    folder = Path(folder)
    tiles_dir = folder / "tiles"
    tiles_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lifelog-world-") as work:
        work_dir = Path(work)
        job_path = work_dir / "job.json"
        job_path.write_text(json.dumps(job, separators=(",", ":")), encoding="utf-8")
        if progress:
            progress("world_render")
        try:
            result = subprocess.run([str(node), str(script), str(job_path), str(work_dir)],
                                    capture_output=True, timeout=TILE_TIMEOUT_SECONDS,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise ValueError("街区绘制超时，请缩小范围后重试。") from None
        if result.returncode:
            detail = (result.stderr or b"").decode("utf-8", errors="replace")
            if any(x in detail for x in ("ERR_MODULE_NOT_FOUND", "signed Tinyworlds DuckDB spatial",
                                         "ERR_DLOPEN_FAILED", "Extension version mismatch",
                                         "module could not be found")):
                if original is not None:
                    # Fall back to the renderer that needs no DuckDB extension.
                    job.pop("original_layers", None)
                    job.pop("height_counts", None)
                    job.update(_upstream_features(osm, xml))
                    job_path.write_text(json.dumps(job, separators=(",", ":")), encoding="utf-8")
                    result = subprocess.run([str(node), str(script), str(job_path), str(work_dir)],
                                            capture_output=True, timeout=TILE_TIMEOUT_SECONDS,
                                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if result.returncode:
                raise ValueError("原版 Tinyworlds 未能画出该街区，请检查地图数据。")
        scene = json.loads((work_dir / "scene.json").read_text(encoding="utf-8"))
        rendered = {w["id"]: w for w in scene.get("windows", [])}
        pipeline = scene.get("pipeline", "")
        for tile in tiles:
            base = f"tile_{tile['id']}_"
            ground_raw = work_dir / (base + "ground.rgba")
            front_raw = work_dir / (base + "front.rgba")
            if not ground_raw.is_file():
                continue
            size = (tile["w"], tile["h"])
            ground = Image.frombytes("RGBA", size, ground_raw.read_bytes())
            front = Image.frombytes("RGBA", size, front_raw.read_bytes())
            cover = _cover_mask(tile, bounds, geo)
            for image, name in ((ground, "ground"), (front, "front")):
                alpha = image.getchannel("A")
                alpha = Image.composite(alpha, Image.new("L", size, 0), cover)
                image.putalpha(alpha)
                target = tiles_dir / f"{tile['cx']}_{tile['cy']}_{name}.png"
                temporary = target.with_name(target.name + ".tmp")
                image.save(temporary, format="PNG")
                temporary.replace(target)
            tile["rendered"] = True
            tile["visible"] = int(rendered.get(tile["id"], {}).get("visible", 0))
    return {"tiles": len(tiles), "pipeline": pipeline, "building_release": release,
            "original": original is not None}
