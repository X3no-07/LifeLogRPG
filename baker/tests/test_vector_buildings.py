"""Vector building rendering tests (baker/render/vector_buildings.py
and the firered callers).

Covers the single-polygon fix: a traced blob holding exactly one
true polygon is drawn from that polygon (facade + roof + ridge),
not from its DP-simplified staircase outline - the outline turns a
small slightly-rotated house into a skewed hexagon with a diagonal
top edge and a notched bottom.
"""
import math
from collections import deque

from PIL import Image, ImageDraw

from baker.render import render_firered_map
from baker.render.vector_buildings import (
    polygon_grid_cells,
    roof_palette,
    single_polygon_blobs,
    trace_large_blobs,
)

W, H = 40, 30
T = 16
BBOX = (-0.005, 0.0, 0.005, 0.02)  # (min_lat, min_lng, max_lat, max_lng)


def _rotated_rect(cx, cy, length, width, deg):
    """Rectangle (float grid coords) rotated deg from horizontal."""
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    hl, hs = length / 2.0, width / 2.0
    return [(cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)
            for dx, dy in ((-hl, -hs), (hl, -hs), (hl, hs), (-hl, hs))]


def _grid_for(pts_list):
    grid = [[0] * W for _ in range(H)]
    for pts in pts_list:
        for (x, y) in polygon_grid_cells(pts, W, H):
            grid[y][x] = 2
    return grid


def _blobs_of(grid):
    """Same connected-component pass as render_firered_map."""
    blob_id = [[-1] * W for _ in range(H)]
    blobs = []
    for y in range(H):
        for x in range(W):
            if grid[y][x] == 2 and blob_id[y][x] < 0:
                bid = len(blobs)
                q = deque([(x, y)])
                blob_id[y][x] = bid
                cells = []
                while q:
                    cx, cy = q.popleft()
                    cells.append((cx, cy))
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        nx, ny = cx + dx, cy + dy
                        if (0 <= nx < W and 0 <= ny < H
                                and grid[ny][nx] == 2
                                and blob_id[ny][nx] < 0):
                            blob_id[ny][nx] = bid
                            q.append((nx, ny))
                blobs.append(cells)
    return blobs, blob_id


def _buildings_for(pts_list, levels=1):
    out = []
    for pts in pts_list:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        area = abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1]
                       - pts[(i + 1) % len(pts)][0] * pts[i][1]
                       for i in range(len(pts))) * 0.5)
        out.append({"pts": list(pts), "levels": levels, "name": "",
                    "area": area, "w": max(xs) - min(xs),
                    "h": max(ys) - min(ys)})
    return out


def _osm_for(pts_list, levels=1):
    """True polygons as OSM lng/lat nodes under BBOX (inverse of
    _project_floats for this bbox)."""
    buildings = []
    for pts in pts_list:
        nodes = [((p[0] / W) * 0.02,
                  (1.0 - p[1] / H) * 0.01 - 0.005) for p in pts]
        buildings.append({"nodes": nodes, "levels": levels, "name": ""})
    return {"roads": [], "water": [], "green": [], "ground": [],
            "buildings": buildings}


def test_single_polygon_blob_uses_true_polygon():
    pts = _rotated_rect(20, 15, 12, 5, 12.0)
    grid = _grid_for([pts])
    blobs, blob_id = _blobs_of(grid)
    traced, _holes, _under = trace_large_blobs(blobs, blob_id, grid, W, H)
    assert 0 in traced  # the house is large enough to trace...
    singles = single_polygon_blobs(
        _buildings_for([pts]), blob_id, grid, W, H, set(traced), blobs)
    # ...but its roof comes from the true rectangle, not the traced
    # pentagon (the trace of this rotated rect is a skewed 5-gon).
    assert list(singles) == [0]
    assert singles[0][0] == [tuple(p) for p in pts]
    assert singles[0][1] == 1


def test_single_polygon_blob_skips_merged_blob():
    # Two houses touching share one blob: neither polygon covers it,
    # so the traced outline stays (no single true outline exists).
    pts1 = _rotated_rect(14, 15, 10, 5, 0.0)
    pts2 = _rotated_rect(24, 15, 10, 5, 0.0)  # 贴边: 栅格化后共用一条边
    grid = _grid_for([pts1, pts2])
    blobs, blob_id = _blobs_of(grid)
    assert len(blobs) == 1
    traced, _holes, _under = trace_large_blobs(blobs, blob_id, grid, W, H)
    singles = single_polygon_blobs(
        _buildings_for([pts1, pts2]), blob_id, grid, W, H,
        set(traced), blobs)
    assert singles == {}


def test_render_single_house_roof_follows_true_polygon():
    """The drawn roof is the true rectangle: pixels inside the true
    polygon but outside the traced outline are roof-coloured, and
    pixels inside the traced outline but outside the true polygon
    (and outside the blob) are not - the skewed outline is only
    backing, never the roof."""
    pts = _rotated_rect(20, 15, 12, 5, 12.0)
    grid = _grid_for([pts])
    blobs, blob_id = _blobs_of(grid)
    traced, _holes, _under = trace_large_blobs(blobs, blob_id, grid, W, H)
    assert len(traced.get(0, [])) == 1
    heights = [[1 if c == 2 else 0 for c in row] for row in grid]
    img = render_firered_map(grid, heights, osm=_osm_for([pts]), bbox=BBOX)
    px = img.load()
    # true-polygon mask vs traced-outline mask (both at T px / cell)
    true_m = Image.new("L", img.size, 0)
    ImageDraw.Draw(true_m).polygon(
        [(x * T, y * T) for x, y in pts], fill=1)
    traced_m = Image.new("L", img.size, 0)
    ImageDraw.Draw(traced_m).polygon(
        [(x * T, y * T) for x, y in traced[0][0]], fill=1)
    tm, trm = true_m.load(), traced_m.load()
    blob_cells = set(blobs[0])
    a_not_b, b_not_a = [], []
    for py in range(img.size[1]):
        for pxx in range(img.size[0]):
            if tm[pxx, py] and not trm[pxx, py]:
                a_not_b.append((pxx, py))
            elif trm[pxx, py] and not tm[pxx, py]:
                b_not_a.append((pxx, py))
    # the geometry must actually exercise both sides of the outline
    assert len(a_not_b) > 500
    b_nonblob = [(x, y) for (x, y) in b_not_a
                 if (x // T, y // T) not in blob_cells]
    assert len(b_nonblob) > 100
    # roof base colour for this blob (variant from its origin cell)
    ox, oy = blobs[0][0]
    variant = (ox * 7 + oy * 13) % 4
    base = roof_palette(variant, 1, False)[0]
    # true roof drawn where the traced outline is not
    # 超采样后边缘像素是混合色: 判“接近屋顶色”(RGB 距离 <= 20) 而不是
    # 精确相等; 实测容差 20 时 a_not_b 有 647 像素、b_nonblob 仍是 0。
    def _near(c1, c2, tol=20):
        return sum((a - b) ** 2 for a, b in zip(c1, c2)) ** 0.5 <= tol
    assert sum(1 for (x, y) in a_not_b if _near(px[x, y], base)) > 500
    # traced outline never drawn as roof outside the true polygon
    assert sum(1 for (x, y) in b_nonblob if _near(px[x, y], base)) == 0
