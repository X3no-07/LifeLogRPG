extends Control
## Only requests the map tiles currently displayed, when explicitly opened.
## These transient preview tiles are never part of an offline map pack.

signal status_changed(note: String)

const TILE_SIZE := 256.0
const DEFAULT_TTL := 7 * 86400
const CACHE_DIR := "user://download-preview-tiles"
const TILE_SOURCE := "https://tile.openstreetmap.org"
const USER_AGENT := "LifeLogRPG/1.0 (+https://github.com/X3no-07/LifeLogRPG)"
const DOWNLOAD_COLOR := Color("#ffd997")
const RADIUS_COLOR := Color("#57eadd")

var center := Vector2.ZERO
var radius_km := 1.0
var has_range := false
var _active := false
var _zoom := 15
var _scale := 1.0
var _tiles: Dictionary = {}
var _requests: Dictionary = {}
var _timer: Timer
var _missing := 0

static func download_bounds(lon: float, lat: float, radius: float) -> Rect2:
    # Same WGS84 rectangle and 5 decimals as baker/download_regions.py.
    var dy := radius / 111.195
    var dx := dy / cos(deg_to_rad(lat))
    var origin := Vector2(snappedf(lon - dx, 0.00001), snappedf(lat - dy, 0.00001))
    var bound_end := Vector2(snappedf(lon + dx, 0.00001), snappedf(lat + dy, 0.00001))
    return Rect2(origin, bound_end - origin)

static func radius_points(lon: float, lat: float, radius: float) -> PackedVector2Array:
    var points := PackedVector2Array()
    var phi := deg_to_rad(lat)
    var lambda := deg_to_rad(lon)
    var distance := radius / 6371.0088
    for i in range(73):
        var angle := TAU * i / 72.0
        var p := asin(sin(phi) * cos(distance) + cos(phi) * sin(distance) * cos(angle))
        var l := lambda + atan2(sin(angle) * sin(distance) * cos(phi),
            cos(distance) - sin(phi) * sin(p))
        points.append(Vector2(rad_to_deg(l), rad_to_deg(p)))
    return points

func _ready() -> void:
    custom_minimum_size = Vector2(540, 320)
    clip_contents = true
    mouse_filter = Control.MOUSE_FILTER_IGNORE
    _timer = Timer.new()
    _timer.one_shot = true
    _timer.wait_time = 0.28
    _timer.timeout.connect(_request_visible)
    add_child(_timer)
    resized.connect(_changed)

func set_range(lon: float, lat: float, radius: float) -> void:
    center = Vector2(lon, lat)
    radius_km = radius
    has_range = true
    _changed()

func set_active(active: bool) -> void:
    _active = active
    if active:
        _changed()
    else:
        if is_instance_valid(_timer): _timer.stop()
        _cancel_requests()

func _changed() -> void:
    if not has_range: return
    var old_zoom := _zoom
    # A 2 km radius fits into the smallest viewport without requesting more
    # than a three-by-three set of visible tiles.
    var metres_per_pixel := 156543.03392 * cos(deg_to_rad(center.y))
    var target := minf(size.x, size.y) * 0.78
    _zoom = clampi(roundi(log(maxf(2.0, target * metres_per_pixel / (radius_km * 2000.0))) / log(2.0)), 12, 16)
    var at_zoom := metres_per_pixel / pow(2.0, _zoom)
    _scale = clampf(target * at_zoom / (radius_km * 2000.0), 0.72, 1.65)
    while _visible_keys().size() > 9 and _zoom > 10:
        _zoom -= 1
        _scale *= 2.0
    if old_zoom != _zoom:
        _cancel_requests()
        _tiles.clear()
    queue_redraw()
    if _active and is_instance_valid(_timer): _timer.start()

func _world(loc: Vector2) -> Vector2:
    var world_size := TILE_SIZE * pow(2.0, _zoom)
    var s := sin(deg_to_rad(loc.y))
    return Vector2((loc.x + 180.0) / 360.0, 0.5 - log((1.0 + s) / (1.0 - s)) / (4.0 * PI)) * world_size

func _canvas(loc: Vector2) -> Vector2:
    return size * 0.5 + (_world(loc) - _world(center)) * _scale

func _visible_keys() -> Array[Vector3i]:
    var origin := _world(center)
    var half := size / (2.0 * _scale)
    var a := (origin - half) / TILE_SIZE
    var b := (origin + half) / TILE_SIZE
    var count := int(pow(2.0, _zoom))
    var out: Array[Vector3i] = []
    for y in range(maxi(0, floori(a.y)), mini(count - 1, floori(b.y)) + 1):
        for x in range(maxi(0, floori(a.x)), mini(count - 1, floori(b.x)) + 1):
            out.append(Vector3i(x, y, _zoom))
    return out

func _cancel_requests() -> void:
    for req: HTTPRequest in _requests.values():
        req.cancel_request()
        req.queue_free()
    _requests.clear()

func _cache_path(key: Vector3i) -> String:
    return "%s/%d-%d-%d.png" % [CACHE_DIR, key.z, key.x, key.y]

func _metadata(path: String) -> Dictionary:
    if not FileAccess.file_exists(path + ".json"): return {}
    var info: Variant = JSON.parse_string(FileAccess.get_file_as_string(path + ".json"))
    return info if info is Dictionary else {}

func _header(headers: PackedStringArray, name: String) -> String:
    for text in headers:
        if text.get_slice(":", 0).strip_edges().to_lower() == name:
            return text.substr(text.find(":") + 1).strip_edges()
    return ""

func _cache(path: String, body: PackedByteArray, headers: PackedStringArray, old: Dictionary = {}) -> void:
    var cache_control := _header(headers, "cache-control").to_lower()
    if cache_control.contains("no-store"):
        DirAccess.remove_absolute(ProjectSettings.globalize_path(path))
        DirAccess.remove_absolute(ProjectSettings.globalize_path(path + ".json"))
        return
    var age := maxi(0, _header(headers, "age").to_int())
    var ttl := DEFAULT_TTL
    for directive in cache_control.split(","):
        if directive.strip_edges().begins_with("max-age="):
            ttl = maxi(0, directive.get_slice("=", 1).to_int() - age)
            break
    if cache_control.contains("no-cache"): ttl = 0
    DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(CACHE_DIR))
    if not body.is_empty():
        var f := FileAccess.open(path, FileAccess.WRITE)
        if f == null: return
        f.store_buffer(body)
        f.close()
    var f := FileAccess.open(path + ".json", FileAccess.WRITE)
    if f:
        var etag := _header(headers, "etag")
        var modified := _header(headers, "last-modified")
        f.store_string(JSON.stringify({"expires": Time.get_unix_time_from_system() + ttl,
            "etag": etag if not etag.is_empty() else old.get("etag", ""),
            "modified": modified if not modified.is_empty() else old.get("modified", "")}))

func _configure_network(req: HTTPRequest) -> void:
    var no_proxy := OS.get_environment("NO_PROXY")
    if no_proxy.is_empty(): no_proxy=OS.get_environment("no_proxy")
    for item in no_proxy.split(","):
        var rule:=item.strip_edges().to_lower().trim_prefix(".")
        if rule=="*" or (not rule.is_empty() and
                (rule=="tile.openstreetmap.org" or "tile.openstreetmap.org".ends_with("."+rule))):
            return
    var proxy:=OS.get_environment("HTTPS_PROXY")
    if proxy.is_empty(): proxy=OS.get_environment("https_proxy")
    if proxy.begins_with("http://"):
        var authority:=proxy.trim_prefix("http://").get_slice("/",0)
        if not authority.contains("@") and authority.count(":")==1:
            var port:=authority.get_slice(":",1)
            if port.is_valid_int() and port.to_int()>0 and port.to_int()<=65535:
                req.set_https_proxy(authority.get_slice(":",0),port.to_int())
    # Keep TLS verification on when the execution environment supplies its trust store.
    var trust:=OS.get_environment("SSL_CERT_FILE")
    if not trust.is_empty() and FileAccess.file_exists(trust):
        var certificate:=X509Certificate.new()
        if certificate.load(trust)==OK:
            req.set_tls_options(TLSOptions.client(certificate))


func _request_visible() -> void:
    if not _active or not has_range or not is_visible_in_tree(): return
    var keys := _visible_keys()
    for key in _tiles.keys():
        if not keys.has(key): _tiles.erase(key)
    for key in _requests.keys():
        if not keys.has(key):
            var req: HTTPRequest = _requests[key]
            req.cancel_request()
            req.queue_free()
            _requests.erase(key)
    _missing = 0
    # For unusual DPI/window sizes, prefer the boundary overlay over bulk tile requests.
    if keys.size() > 9:
        _cancel_requests()
        status_changed.emit("底图未加载，仅显示坐标与范围。")
        return
    for key in keys:
        if _tiles.has(key) or _requests.has(key): continue
        var path := _cache_path(key)
        var meta := _metadata(path)
        if FileAccess.file_exists(path):
            var img := Image.new()
            if img.load(path) == OK and img.get_size() == Vector2i(256, 256):
                _tiles[key] = ImageTexture.create_from_image(img)
                var expiry: float = float(meta.get("expires", FileAccess.get_modified_time(path) + DEFAULT_TTL))
                if expiry >= Time.get_unix_time_from_system(): continue
        var req := HTTPRequest.new()
        req.timeout = 7.0
        req.body_size_limit = 512 * 1024
        _configure_network(req)
        add_child(req)
        var headers := PackedStringArray(["User-Agent: " + USER_AGENT, "Accept: image/png"])
        var etag := str(meta.get("etag", ""))
        var modified := str(meta.get("modified", ""))
        if _tiles.has(key) and not etag.is_empty(): headers.append("If-None-Match: " + etag)
        if _tiles.has(key) and not modified.is_empty(): headers.append("If-Modified-Since: " + modified)
        _requests[key] = req
        req.request_completed.connect(_tile_result.bind(key, req, path, meta), CONNECT_ONE_SHOT)
        var result := req.request("%s/%d/%d/%d.png" % [TILE_SOURCE, key.z, key.x, key.y], headers)
        if result != OK:
            _requests.erase(key)
            req.queue_free()
            _missing += 1
    _publish_status()
    queue_redraw()

func _tile_result(result: int, response: int, headers: PackedStringArray, body: PackedByteArray,
        key: Vector3i, req: HTTPRequest, path: String, old: Dictionary) -> void:
    if _requests.get(key) != req: return
    _requests.erase(key)
    req.queue_free()
    if result == HTTPRequest.RESULT_SUCCESS and response == 304 and _tiles.has(key):
        _cache(path, PackedByteArray(), headers, old)
    elif result == HTTPRequest.RESULT_SUCCESS and response == 200:
        var img := Image.new()
        if img.load_png_from_buffer(body) == OK and img.get_size() == Vector2i(256, 256):
            _tiles[key] = ImageTexture.create_from_image(img)
            _cache(path, body, headers)
        else: _missing += 1
    else: _missing += 1
    _publish_status()
    queue_redraw()

func _publish_status() -> void:
    if not _requests.is_empty():
        status_changed.emit("正在加载预览底图…")
    elif _missing > 0:
        status_changed.emit("底图暂不可用，仅显示坐标与范围。" if _tiles.is_empty() else "部分底图暂不可用，范围仍可预览。")
    else:
        status_changed.emit("右上方可调整半径。")

func _draw() -> void:
    draw_rect(Rect2(Vector2.ZERO, size), Color("#19323c"))
    if not has_range: return
    var origin := _world(center)
    for x in range(0, ceili(size.x), 40): draw_line(Vector2(x, 0), Vector2(x, size.y), Color("#2c4954"))
    for y in range(0, ceili(size.y), 40): draw_line(Vector2(0, y), Vector2(size.x, y), Color("#2c4954"))
    for key: Vector3i in _tiles:
        if key.z != _zoom: continue
        var p := size * 0.5 + (Vector2(key.x, key.y) * TILE_SIZE - origin) * _scale
        draw_texture_rect(_tiles[key], Rect2(p, Vector2.ONE * TILE_SIZE * _scale), false)
    var b := download_bounds(center.x, center.y, radius_km)
    var top_left := _canvas(Vector2(b.position.x, b.end.y))
    var bottom_right := _canvas(Vector2(b.end.x, b.position.y))
    var square := Rect2(top_left, bottom_right - top_left)
    draw_rect(square, Color(0.025, 0.10, 0.13, 0.24))
    draw_rect(square, DOWNLOAD_COLOR, false, 2.5)
    var ring := PackedVector2Array()
    for point in radius_points(center.x, center.y, radius_km):
        ring.append(_canvas(point))
    draw_polyline(ring, Color("#123538"), 6.0, true)
    draw_polyline(ring, RADIUS_COLOR, 3.0, true)
    draw_circle(size / 2.0, 6.0, Color("#123538"))
    draw_circle(size / 2.0, 3.5, RADIUS_COLOR)
    var note := "© OpenStreetMap contributors"
    var font := ThemeDB.fallback_font
    var note_width := font.get_string_size(note, HORIZONTAL_ALIGNMENT_LEFT, -1, 13).x
    draw_rect(Rect2(size.x - note_width - 16, size.y - 25, note_width + 16, 25), Color("#172a34"))
    draw_string(font, Vector2(size.x - note_width - 8, size.y - 8), note,
        HORIZONTAL_ALIGNMENT_LEFT, -1, 13, Color.WHITE)
