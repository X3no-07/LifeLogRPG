"""Crop the West Lake Tinyworlds atlas with the original replay projection."""
from dataclasses import dataclass
import json
import math
from pathlib import Path

from PIL import Image

WIDTH, HEIGHT = 1440, 880
EARTH_RADIUS = 6371008.8  # Tinyworlds projection.ts


@dataclass(frozen=True)
class Frame:
    ground: Image.Image
    foreground: Image.Image
    project: object
    vertical_pixels_per_metre: float


def _map_point(lon, lat, geo):
    rad = math.pi / 180
    east = (lon - geo["lon0"]) * rad * EARTH_RADIUS * math.cos(geo["lat0"] * rad)
    north = (lat - geo["lat0"]) * rad * EARTH_RADIUS
    angle = geo["betaDeg"] * rad
    p = east * math.sin(angle) + north * math.cos(angle)
    q = east * math.cos(angle) - north * math.sin(angle)
    return (p + q) * geo["k"], (q - p) * geo["k"] / 2


def _frame_box(points):
    xs, ys = zip(*points)
    # This is the exact framing used by hang-export.mjs in the original recording.
    x = math.floor((min(xs) + max(xs) - WIDTH) / 2 + .5)
    y = math.floor((min(ys) + max(ys) - HEIGHT) / 2 - 14 + .5)
    return x, y, x + WIDTH, y + HEIGHT


def open_frame(route, folder=None):
    if folder is None:
        folder = Path(__file__).resolve().parent.parent / "data" / "westlake_tinyworlds"
    if not (folder / "atlas.json").is_file():
        return None
    meta = json.loads((folder / "atlas.json").read_text(encoding="utf-8"))
    geo, rect = meta["geo"], meta["rect"]
    points = [_map_point(*position, geo) for position in route]
    x0, y0, x1, y1 = _frame_box(points)
    ax, ay = rect["x0"], rect["y0"]
    if not (ax <= x0 and ay <= y0 and x1 <= ax + rect["w"] and y1 <= ay + rect["h"]):
        return None
    if any(not (90 <= x - x0 <= WIDTH - 90 and 70 <= y - y0 <= HEIGHT - 85) for x, y in points):
        return None
    box = x0 - ax, y0 - ay, x1 - ax, y1 - ay

    def project(position):
        x, y = _map_point(*position, geo)
        return x - x0, y - y0

    with Image.open(folder / "ground.png") as ground, Image.open(folder / "front.png") as front:
        if ground.size != front.size or ground.size != (rect["w"], rect["h"]):
            raise ValueError("西湖原版美术包不完整，请重新解压试玩包。")
        return Frame(ground.crop(box), front.convert("RGBA").crop(box), project,
                     geo["k"] * math.sqrt(1.5))


def open_region_frame(route, root=None):
    """Use the first installed atlas that contains the entire original-art view."""
    if root is None:
        root = Path(__file__).resolve().parent.parent / "data" / "tinyworlds_regions"
    if not root.is_dir():
        return None
    import re
    for folder in sorted(root.iterdir()):
        if (not re.fullmatch(r"lifelog-[0-9a-f]{16}", folder.name)
                or folder.is_symlink() or not folder.is_dir()):
            continue
        try:
            frame = open_frame(route, folder)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if frame is not None:
            return frame
    return None
