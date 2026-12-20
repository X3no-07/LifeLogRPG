extends RefCounted
## Immutable view of one generated district: walk graph, mask, tiles and places.
## Shared by the exploration scene and the headless simulation tests.

const MASK_BLOCKED := 0
const MASK_WALK := 1
const MASK_PLAZA := 2
const MASK_BRIDGE := 3
const MASK_FANTASY := 4
const MASK_WATER := 5
const WORLD_REAL := 0
const WORLD_FANTASY := 1

var district: Dictionary = {}
var geo: Dictionary = {}
var nodes: Array = []            # [{id, osm, x, y}]
var node_index: Dictionary = {}  # "n123" -> index
var adj: Array = []              # per node: [[other_idx, metres], ...]
var fantasy_adj: Array = []      # per node: extra fantasy-only edges
var mask_image: Image
var mask_meta: Dictionary = {}
var places: Dictionary = {}      # id -> place dict
var tiles: Array = []
var tile_size := 1024
var dir := ""


static func load_dir(folder: String) -> RefCounted:
    var data = load("res://scripts/world/world_data.gd").new()
    data.dir = folder
    var path := folder.path_join("district.json")
    if not FileAccess.file_exists(path):
        return null
    var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
    if not parsed is Dictionary or not parsed.has("graph"):
        return null
    data.district = parsed
    data.geo = parsed.get("geo", {})
    data.nodes = parsed["graph"].get("nodes", [])
    for i in range(data.nodes.size()):
        data.node_index[str(data.nodes[i]["id"])] = i
        data.adj.append([])
        data.fantasy_adj.append([])
    for edge in parsed["graph"].get("edges", []):
        var a := int(edge["a"])
        var b := int(edge["b"])
        var m := float(edge["m"])
        if a < 0 or b < 0 or a >= data.adj.size() or b >= data.adj.size():
            continue
        data.adj[a].append([b, m])
        data.adj[b].append([a, m])
    for bridge in parsed.get("fantasy", {}).get("bridges", []):
        var a: Variant = data.node_index.get(str(bridge.get("a", "")))
        var b: Variant = data.node_index.get(str(bridge.get("b", "")))
        if a == null or b == null:
            continue
        var gap := float(bridge.get("gap_m", 50.0))
        data.fantasy_adj[int(a)].append([int(b), gap])
        data.fantasy_adj[int(b)].append([int(a), gap])
    for place in parsed.get("places", []):
        data.places[str(place["id"])] = place
    data.tiles = parsed.get("tiles", {}).get("items", [])
    data.tile_size = int(parsed.get("tiles", {}).get("size", 1024))
    data.mask_meta = parsed.get("mask", {})
    var mask_path := folder.path_join(str(data.mask_meta.get("file", "mask.png")))
    var image := Image.new()
    if FileAccess.file_exists(mask_path) and image.load_png_from_buffer(FileAccess.get_file_as_bytes(mask_path)) == OK:
        data.mask_image = image
    return data


func place(id: String) -> Dictionary:
    return places.get(id, {})


func place_xy(id: String) -> Vector2:
    var p: Dictionary = places.get(id, {})
    return Vector2(float(p.get("x", 0.0)), float(p.get("y", 0.0)))


func node_xy(idx: int) -> Vector2:
    if idx < 0 or idx >= nodes.size():
        return Vector2.ZERO
    return Vector2(float(nodes[idx]["x"]), float(nodes[idx]["y"]))


func node_of(place_id: String) -> int:
    var p: Dictionary = places.get(place_id, {})
    var key := str(p.get("node", ""))
    return int(node_index.get(key, -1))


# ---- projection (identical to runtime_tinyworlds/upstream/projection.js) ----
func project(x_m: float, y_m: float) -> Vector2:
    var k := float(geo.get("k", 0.8))
    # p = north = y_m, q = east = x_m, beta = 0
    return Vector2((y_m + x_m) * k, (x_m - y_m) * k * 0.5)


func unproject(px: float, py: float) -> Vector2:
    var k := maxf(0.0001, float(geo.get("k", 0.8)))
    var total := px / k       # p + q
    var diff := 2.0 * py / k  # q - p
    var north := (total - diff) * 0.5
    var east := (total + diff) * 0.5
    return Vector2(east, north)


# ---- walkability -----------------------------------------------------------
func code_at(x_m: float, y_m: float) -> int:
    if mask_image == null:
        return MASK_WALK
    var cell := float(mask_meta.get("cell_m", 2.0))
    var col := int(floor((x_m - float(mask_meta.get("origin_x", 0.0))) / cell))
    var row := int(floor((float(mask_meta.get("origin_y", 0.0)) - y_m) / cell))
    if col < 0 or row < 0 or col >= mask_image.get_width() or row >= mask_image.get_height():
        return MASK_BLOCKED
    return mask_image.get_pixel(col, row).r8


func code_at_idx(col: int, row: int) -> int:
    if mask_image == null or col < 0 or row < 0 or col >= mask_image.get_width() or row >= mask_image.get_height():
        return MASK_BLOCKED
    return mask_image.get_pixel(col, row).r8


func walkable(x_m: float, y_m: float, world: int) -> bool:
    var code := code_at(x_m, y_m)
    if code == MASK_WALK or code == MASK_PLAZA or code == MASK_BRIDGE:
        return true
    return world == WORLD_FANTASY and code == MASK_FANTASY


func cell_of(x_m: float, y_m: float) -> Vector2i:
    var cell := float(mask_meta.get("cell_m", 2.0))
    return Vector2i(int(floor((x_m - float(mask_meta.get("origin_x", 0.0))) / cell)),
                    int(floor((float(mask_meta.get("origin_y", 0.0)) - y_m) / cell)))


func cell_center(col: int, row: int) -> Vector2:
    var cell := float(mask_meta.get("cell_m", 2.0))
    return Vector2(float(mask_meta.get("origin_x", 0.0)) + (col + 0.5) * cell,
                   float(mask_meta.get("origin_y", 0.0)) - (row + 0.5) * cell)


func nearest_walkable(x_m: float, y_m: float, world: int, max_rings: int = 60) -> Vector2:
    """Breadth-first search over the mask for the closest standable cell."""
    var start := cell_of(x_m, y_m)
    if _cell_walkable(start.x, start.y, world):
        return Vector2(x_m, y_m)
    for ring in range(1, max_rings + 1):
        var best := Vector2.INF
        var best_d := INF
        for dx in range(-ring, ring + 1):
            for dy in range(-ring, ring + 1):
                if maxi(absi(dx), absi(dy)) != ring:
                    continue
                var col := start.x + dx
                var row := start.y + dy
                if not _cell_walkable(col, row, world):
                    continue
                var centre := cell_center(col, row)
                var d := centre.distance_squared_to(Vector2(x_m, y_m))
                if d < best_d:
                    best_d = d
                    best = centre
        if best_d < INF:
            return best
    return Vector2.INF


func _cell_walkable(col: int, row: int, world: int) -> bool:
    var code := code_at_idx(col, row)
    if code == MASK_WALK or code == MASK_PLAZA or code == MASK_BRIDGE:
        return true
    return world == WORLD_FANTASY and code == MASK_FANTASY


func nearest_node(x_m: float, y_m: float, fantasy: bool = false) -> int:
    var best := -1
    var best_d := INF
    for i in range(nodes.size()):
        var d := Vector2(float(nodes[i]["x"]), float(nodes[i]["y"])).distance_squared_to(Vector2(x_m, y_m))
        if d < best_d:
            best_d = d
            best = i
    return best


# ---- routing ---------------------------------------------------------------
func shortest_path(from_idx: int, to_idx: int, world: int = WORLD_REAL) -> Array:
    """A* over the walk graph; fantasy adds the floating bridge edges."""
    if from_idx < 0 or to_idx < 0 or from_idx >= nodes.size() or to_idx >= nodes.size():
        return []
    if from_idx == to_idx:
        return [from_idx]
    var goal := node_xy(to_idx)
    var open: Array = [[0.0, from_idx]]
    var came: Dictionary = {}
    var cost: Dictionary = {from_idx: 0.0}
    while not open.is_empty():
        var best := 0
        for i in range(1, open.size()):
            if open[i][0] < open[best][0]:
                best = i
        var item: Array = open[best]
        open.remove_at(best)
        var current: int = item[1]
        if current == to_idx:
            var chain: Array = [to_idx]
            while came.has(chain[-1]):
                chain.append(came[chain[-1]])
            chain.reverse()
            return chain
        var here := node_xy(current)
        for edge in _edges_from(current, world):
            var other: int = edge[0]
            var total: float = float(cost[current]) + float(edge[1])
            if total < float(cost.get(other, INF)):
                cost[other] = total
                came[other] = current
                open.append([total + here.distance_to(node_xy(other)) * 0.2 + node_xy(other).distance_to(goal), other])
    return []


func _edges_from(idx: int, world: int) -> Array:
    if world == WORLD_FANTASY:
        return adj[idx] + fantasy_adj[idx]
    return adj[idx]


func path_length(path: Array) -> float:
    var total := 0.0
    for i in range(path.size() - 1):
        total += node_xy(path[i]).distance_to(node_xy(path[i + 1]))
    return total


func start_node_for(world: int) -> int:
    return node_of("home")


func tile_for_projected(p: Vector2) -> Dictionary:
    for tile in tiles:
        if p.x >= float(tile["x0"]) and p.x < float(tile["x0"]) + float(tile["w"]) \
                and p.y >= float(tile["y0"]) and p.y < float(tile["y0"]) + float(tile["h"]):
            return tile
    return {}
