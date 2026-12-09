extends Node
## The browser keeps map packs and generated replays locally; the server runs
## the same Python worker temporarily and returns only this session's files.
signal finished(result: Variant)
signal connected

const SUFFIXES := [".osm.gz", ".scene-surfaces.json.gz", ".overture-buildings.json.gz", ".overture-ocean.json.gz", ".water-areas.json.gz", ".elevation.json.gz", ".focus.json"]
const CACHE := "user://map-packs"
var _request: HTTPRequest
var _origin := ""
var _ready_for_jobs := false
var _job_dir := ""

func start_session() -> void:
    _origin = str(JavaScriptBridge.eval("window.location.origin"))
    var init := HTTPRequest.new()
    add_child(init)
    init.request_completed.connect(func(code:int, status:int, _headers:PackedStringArray, _body:PackedByteArray):
        _ready_for_jobs = code == HTTPRequest.RESULT_SUCCESS and status == 200
        init.queue_free()
        connected.emit())
    var err := init.request(_origin + "/api/session")
    if err != OK:
        init.queue_free()
        connected.emit()

func available() -> bool:
    return _ready_for_jobs

func _catalog() -> Dictionary:
    var path := CACHE.path_join("regions.json")
    if not FileAccess.file_exists(path): return {"regions": []}
    var data:Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
    return data if data is Dictionary and data.get("regions") is Array else {"regions": []}

func _client_maps() -> Dictionary:
    var catalog := _catalog()
    var files := {}
    var valid_id := RegEx.create_from_string("^pack-[a-f0-9]{14}$")
    for entry in catalog["regions"]:
        if not entry is Dictionary: continue
        var id := str(entry.get("id", ""))
        if valid_id.search(id) == null: continue
        for suffix in SUFFIXES:
            var filename: String = id + str(suffix)
            var path := CACHE.path_join("regions").path_join(filename)
            if FileAccess.file_exists(path):
                files[filename] = Marshalls.raw_to_base64(FileAccess.get_file_as_bytes(path))
    return {"entries": catalog["regions"], "files": files}

func submit(payload: Dictionary, job_dir: String) -> Error:
    if not available(): return ERR_UNCONFIGURED
    _job_dir = job_dir
    _request = HTTPRequest.new()
    _request.timeout = 190
    _request.body_size_limit = 64 * 1024 * 1024
    add_child(_request)
    _request.request_completed.connect(_on_complete)
    var body := JSON.stringify({"payload": payload, "maps": _client_maps()})
    var err := _request.request(_origin + "/api/run", ["Content-Type: application/json"], HTTPClient.METHOD_POST, body)
    if err != OK:
        _request.queue_free()
        _request = null
    return err

func cancel() -> void:
    if is_instance_valid(_request):
        _request.cancel_request()
        _request.queue_free()
        _request = null
    var cancel_request := HTTPRequest.new()
    add_child(cancel_request)
    cancel_request.request_completed.connect(func(_a:int,_b:int,_c:PackedStringArray,_d:PackedByteArray): cancel_request.queue_free())
    if cancel_request.request(_origin + "/api/cancel", ["Content-Type: application/json"], HTTPClient.METHOD_POST, "{}") != OK:
        cancel_request.queue_free()

func _write_file(path:String, encoded:String) -> bool:
    if DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(path.get_base_dir())) != OK: return false
    var file := FileAccess.open(path, FileAccess.WRITE)
    if file == null: return false
    file.store_buffer(Marshalls.base64_to_raw(encoded))
    file.close()
    return true

func _save_catalog(catalog:Dictionary, files:Dictionary) -> bool:
    var entries:Variant = catalog.get("regions")
    if not entries is Array: return false
    var valid_id := RegEx.create_from_string("^pack-[a-f0-9]{14}$")
    var allowed := {}
    for entry in entries:
        if not entry is Dictionary: return false
        var id := str(entry.get("id", ""))
        if valid_id.search(id) == null: return false
        allowed[id] = true
    for name in files:
        if not name is String or name.length() < 20: return false
        var id: String = str(name).substr(0,19)
        if not allowed.has(id) or name.substr(19) not in SUFFIXES or not files[name] is String: return false
        if not _write_file(CACHE.path_join("regions").path_join(name), files[name]): return false
    var before := _catalog()
    for entry in before["regions"]:
        if entry is Dictionary:
            var id := str(entry.get("id", ""))
            if valid_id.search(id) and not allowed.has(id):
                var archive := "user://map-trash".path_join(id + "-" + str(Time.get_unix_time_from_system()).replace(".","-"))
                if DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(archive)) != OK: return false
                for suffix in SUFFIXES:
                    var path := ProjectSettings.globalize_path(CACHE.path_join("regions").path_join(id + suffix))
                    if FileAccess.file_exists(path) and DirAccess.rename_absolute(path, ProjectSettings.globalize_path(archive.path_join(id + suffix))) != OK: return false
    if DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(CACHE)) != OK: return false
    var file := FileAccess.open(CACHE.path_join("regions.json"), FileAccess.WRITE)
    if file == null: return false
    file.store_string(JSON.stringify(catalog))
    file.close()
    return true

func _on_complete(code:int, status:int, _headers:PackedStringArray, body:PackedByteArray) -> void:
    if is_instance_valid(_request): _request.queue_free()
    _request = null
    if code != HTTPRequest.RESULT_SUCCESS:
        finished.emit({"ok":false,"message":"无法连接试玩服务，请检查网络后重试。"})
        return
    var packet:Variant = JSON.parse_string(body.get_string_from_utf8())
    if status != 200 or not packet is Dictionary:
        var message := str(packet.get("detail", "试玩服务暂时不可用。")) if packet is Dictionary else "试玩服务暂时不可用。"
        if status == 401: _ready_for_jobs = false; start_session()
        finished.emit({"ok":false,"message":message})
        return
    var catalog:Variant = packet.get("catalog")
    var maps:Variant = packet.get("maps")
    var artifacts:Variant = packet.get("artifacts")
    var result:Variant = packet.get("result")
    if not catalog is Dictionary or not maps is Dictionary or not artifacts is Dictionary or not result is Dictionary:
        finished.emit({"ok":false,"message":"试玩服务返回的数据不完整。"})
        return
    if not _save_catalog(catalog,maps):
        finished.emit({"ok":false,"message":"无法保存浏览器中的地图缓存。"})
        return
    var valid_artifact := RegEx.create_from_string("^([0-9]{1,2}/)*(iso(-ground|-front|-cover)?|travel|pin-map)\\.(json|png)$")
    var output := _job_dir.path_join("output")
    for name in artifacts:
        if not name is String or valid_artifact.search(name) == null or not artifacts[name] is String or not _write_file(output.path_join(name), artifacts[name]):
            finished.emit({"ok":false,"message":"无法保存生成的回放。"})
            return
    for key in ["log_path", "map_path"]:
        if result.has(key) and not str(result[key]).is_empty():
            var relative := str(result[key])
            if valid_artifact.search(relative) == null:
                finished.emit({"ok":false,"message":"生成的回放路径无效。"})
                return
            result[key] = output.path_join(relative)
    finished.emit(result)
