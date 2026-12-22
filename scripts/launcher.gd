extends "res://scripts/launcher_ui.gd"
const TravelScene := preload("res://scripts/travel_replay.gd")
const ReplayHistory := preload("res://scripts/replay_history.gd")
const ReplayScene := preload("res://scenes/diary_replay.tscn")
const START_WORKER := "import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module('baker.launcher_worker',run_name='__main__',alter_sys=True)"
const BAKE_TIMEOUT_SECONDS := 180
# 网页版没有本地 Python，烘焙改走用户电脑上的服务（Cloudflare Tunnel）。
# token 随网页构建公开，只能挡乱扫；服务端靠 action 白名单+单任务兜底。
const BAKER_URL := "https://baker.x3no07.top"
const BAKER_TOKEN := "vpwj9ed2I77POYiAbmqLySTEqUTHBxym"
const WEB_JOB_TIMEOUT_SECONDS := 900
var _web_busy := false
var _web_cancelled := false
const BAKE_STAGES := {"place_lookup":"在线搜索地点","local_places":"读取本机地图地点","download_elevation":"正在下载地形海拔","download_landcover":"下载同一区域的 ESA 卫星地表","download_water":"补齐本区不完整的水面边界","download_overture":"下载并去重 Overture 建筑轮廓","download_ocean":"检查并裁切 Overture 海面","download":"下载所选地区路网和地图数据","download_backup":"主地图源不可用，正在尝试备用源","validate_download":"验证数据与统计图层","save_region":"保存离线地图包","map":"在离线地图里找景点、计算路线", "render":"绘制斜视像素地图","world_map":"读取街区路网，挑选家与故事点","world_scene":"准备街区场景数据","world_render":"绘制街区斜视像素分块"}
var _replay_scene: Node
var _job_dir := ""
var _worker_pid := -1
var _worker_timer: Timer
var _worker_started_msec := 0
var _elapsed_seconds := -1
var _stage_label := ""
var _op := ""
var _draft := ""
var _route_city := ""
var _duration := 30.0
const PINS_PATH := "user://saved-places.json"
var _saved_pins: Dictionary = {}
var _temporary_pins: Array = []
const CrossRegionDialog := preload("res://scripts/cross_region_dialog.gd")
var _cross_dialog: ConfirmationDialog
var _cross_pin_area:=""

func _ready() -> void:
    super._ready()
    cross_region_requested.connect(_open_cross_region)
    run_requested.connect(_preview)
    history_requested.connect(_show_saved_replays)
    history_replay_requested.connect(_play_saved_replay)
    history_delete_requested.connect(_delete_saved_replay)
    region_delete_requested.connect(func(area:String,pack_id:String): _run_job("delete_pack",{"area":area,"pack_id":pack_id}))
    search_requested.connect(_search)
    review_approved.connect(_confirmed)
    regional_download_requested.connect(func(data:Dictionary): _run_job("download_pack",data))
    region_search_requested.connect(func(query:String,scope:String,center:Array):
        _run_job("place_lookup",{"query":query,"search_region":scope,"search_center":center}))
    local_places_requested.connect(func(label:String): _run_job("local_places",{"city":label}))
    pin_map_requested.connect(_make_pin_map)
    local_map_requested.connect(_make_local_map)
    pin_added.connect(_accept_pin)
    if FileAccess.file_exists(PINS_PATH):
        var decoded:Variant=JSON.parse_string(FileAccess.get_file_as_string(PINS_PATH))
        if decoded is Dictionary:
            _saved_pins=decoded
    cancel_requested.connect(_cancel_worker)
    world_create_requested.connect(_create_world)
    world_continue_requested.connect(_continue_world)
    _worker_timer=Timer.new()
    _worker_timer.wait_time=.15
    _worker_timer.timeout.connect(_check_worker)
    add_child(_worker_timer)

const WorldExploreScene := "res://scripts/world/world_explore.gd"
var _world_scene: Node

func _pack_entry(city_name: String) -> Dictionary:
    for item in _region_options:
        var ident := str(item.get("id", ""))
        if str(item.get("city", "")) == city_name and ident.begins_with("pack-"):
            return item
    return {}

func _world_folder(city_name: String) -> String:
    var entry := _pack_entry(city_name)
    if entry.is_empty():
        return ""
    return ProjectSettings.globalize_path("user://worlds").path_join(str(entry["id"])).replace("\\", "/")

func _create_world(city_name: String) -> void:
    if busy or is_instance_valid(_world_scene):
        return
    if OS.has_feature("web"):
        show_status("网页版暂不支持自由探索；请用桌面版创建世界。", true)
        return
    if _pack_entry(city_name).is_empty():
        show_status("请先下载一个地区地图，再在这个街区创建世界。", true)
        return
    var folder := _world_folder(city_name)
    _route_city = city_name
    _run_job("world_build", {"world_dir": folder, "seed": int(Time.get_unix_time_from_system()) % 100000})

func _continue_world(city_name: String) -> void:
    if busy or is_instance_valid(_world_scene):
        return
    var folder := _world_folder(city_name)
    if folder == "" or not FileAccess.file_exists(folder.path_join("district.json")):
        show_status("这个地图还没有世界，请先点「创建世界」。", true)
        return
    _open_world(folder, {})

func _open_world(folder: String, options: Dictionary) -> void:
    if is_instance_valid(_world_scene):
        return
    var script: Variant = load(WorldExploreScene)
    if script == null:
        show_status("探索场景无法加载。", true)
        return
    var scene: Node = script.new()
    if not scene.setup(folder, options):
        show_status("街区资源不完整，请删除后重新创建世界。", true)
        return
    scene.return_requested.connect(_close_world)
    _world_scene = scene
    hide()
    add_sibling(scene)
    print("WORLD_READY ", folder)

func _close_world() -> void:
    if is_instance_valid(_world_scene):
        _world_scene.queue_free()
    _world_scene = null
    show()
    diary.grab_focus()

func _open_cross_region() -> void:
    if busy: return
    if not is_instance_valid(_cross_dialog):
        _cross_dialog=CrossRegionDialog.new()
        add_child(_cross_dialog)
        _cross_dialog.lookup_requested.connect(func(side:String,area:String,query:String):
            _run_job("cross_search",{"side":side,"area":area,"query":query}))
        _cross_dialog.pin_map_requested.connect(_open_cross_pin_map)
        _cross_dialog.bake_requested.connect(func(params:Dictionary): _run_job("cross_bake",params))
    var areas:Array=[]
    for item in _region_options:
        var id:=str(item.get("id",""))
        if id.begins_with("pack-"): areas.append(str(item.get("city","")))
    duration.apply()
    _cross_dialog.start(areas,_city_value(city.selected),duration.value,diary.text)

func _open_cross_pin_map(area:String,focus:Dictionary) -> void:
    if busy or area.is_empty(): return
    _cross_pin_area=area
    var details:Dictionary={"city":area}
    if focus.has("lon") and focus.has("lat"):
        details.merge({"lon":focus["lon"],"lat":focus["lat"],"focus_name":focus.get("name","")})
    _run_job("cross_pin_map",details)
    if _worker_pid==-1 and is_instance_valid(_cross_dialog): _cross_dialog.set_working(false)


func _open_replay(path: String) -> void:
    if is_instance_valid(_replay_scene): return
    _replay_scene=TravelScene.new() if path.get_file()=="travel.json" else ReplayScene.instantiate()
    _replay_scene.replay_path=path
    _replay_scene.return_requested.connect(_close_replay)
    hide()
    add_sibling(_replay_scene)
    print("REPLAY_READY ",path)

func _close_replay() -> void:
    _replay_scene.queue_free()
    _replay_scene=null
    show()
    if history_view.visible: history_list.grab_focus()
    elif review.visible: route_list.grab_focus()
    else: diary.grab_focus()

func _show_saved_replays() -> void:
    if busy or is_instance_valid(_replay_scene): return
    show_history(ReplayHistory.scan())

func _delete_saved_replay(job:String) -> void:
    if busy or not history_view.visible or is_instance_valid(_replay_scene): return
    if not ReplayHistory.remove(job):
        set_history_status("无法删除这条回放，请稍后重试。",true)
        return
    show_history(ReplayHistory.scan())
    set_history_status("已删除回放，地图未改动。")


func _play_saved_replay(job:String) -> void:
    if busy or not history_view.visible or is_instance_valid(_replay_scene): return
    var entry:=ReplayHistory.inspect(job,true)
    if entry.is_empty():
        set_history_status("这条存档缺失或损坏，无法播放。",true)
        return
    _open_replay(entry["path"])

func _preview(input:String,duration:float,city_name:String) -> void:
    _draft=input
    _route_city=city_name
    _duration=duration
    _temporary_pins.clear()
    _run_job("preview",{"suggested_stops":preselected_local_route()})

func _search(query:String) -> void:
    _run_job("search",{"query":query})

var _bike_selection: Array = []

func _confirmed(selected:Array) -> void:
    for i in range(selected.size()-1):
        if selected[i].get("mode_to_next","walking")=="bicycling":
            _bike_selection=selected.duplicate(true)
            _run_job("bike_plan",{"stops":_bike_selection})
            return
    _run_job("bake",{"stops":selected})


func _confirm_bicycle(result:Dictionary) -> void:
    review_status("")
    var dialog:=ConfirmationDialog.new()
    dialog.title="确认骑行方案"
    dialog.ok_button_text="采用方案并生成回放"
    dialog.cancel_button_text="返回修改"
    dialog.min_size=Vector2i(700,320)
    var scroll:=ScrollContainer.new()
    scroll.custom_minimum_size=Vector2(690,280)
    var detail:=Label.new()
    detail.custom_minimum_size.x=650
    detail.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    var lines:Array[String]=[]
    var segment:=0
    var walk_only:=false
    var pickup:=false
    for row in result.get("stages",[]):
        var idx:=int(row.get("segment",0))
        if idx!=segment:
            lines.append("第 %d 段" % idx)
            segment=idx
        var kind:=str(row.get("connection",""))
        walk_only=walk_only or kind=="全程步行建议"
        pickup=pickup or kind=="步行接驳"
        if kind in ["","推行接驳","步行接驳"]: kind="骑行" if row.get("mode","")=="bicycling" else "步行"
        lines.append("%s · %d 米  |  %s → %s" % [kind,int(row.get("meters",0)),str(row.get("start","")),str(row.get("end",""))])
    if walk_only: lines.append("未找到明显省时的骑行组合；标为「全程步行建议」的段落不会显示为骑行。")
    if pickup: lines.append("此方案需在骑行起点取车或在骑行终点还车，程序未核实车辆是否可用。")
    detail.text="\n".join(lines)
    scroll.add_child(detail)
    dialog.add_child(scroll)
    add_child(dialog)
    var chosen:=_bike_selection.duplicate(true)
    _bike_selection=[]
    dialog.confirmed.connect(func():
        dialog.queue_free()
        _run_job("bake",{"stops":chosen}))
    dialog.canceled.connect(dialog.queue_free)
    dialog.popup_centered()


func _make_pin_map(focus:Dictionary) -> void:
    var params:Dictionary={}
    if focus.has("lon") and focus.has("lat"):
        params={"lon":focus["lon"],"lat":focus["lat"],"focus_name":focus.get("name","")}
    _run_job("pin_map",params)

func _make_local_map(area:String,focus:Dictionary) -> void:
    var extra: Dictionary={"city":area}
    if focus.has("lon") and focus.has("lat"):
        extra.merge({"lon":focus["lon"],"lat":focus["lat"],"focus_name":focus.get("name","")})
    _run_job("local_map",extra)


func _pins_for_city() -> Array:
    var known:Variant=_saved_pins.get(_route_city,[])
    var merged:Array=known.duplicate(true) if known is Array else []
    if _route_city=="济宁" and _draft.contains("济宁测试点") and not merged.any(func(p): return p.get("name","")=="济宁测试点"):
        # Fixed public QA starting point, not a geocoded home address or a saved user pin.
        merged.append({"name":"济宁测试点","kind":"pin","osm":"20261203001",
            "lon":116.6099138,"lat":35.40826595,"category":"user_pin"})
    for demo_pin in bundled_example_pins(_route_city,_draft):
        if not merged.any(func(p): return p.get("name")==demo_pin.get("name")):
            merged.append(demo_pin)
    for temporary in _temporary_pins:
        merged=merged.filter(func(old): return old is Dictionary and old.get("name")!=temporary.get("name"))
        merged.append(temporary)
    return merged

func _accept_pin(point:Dictionary,remember:bool) -> void:
    var fallback_message:=""
    if remember:
        var old:Variant=_saved_pins.get(_route_city,[])
        var items:Array=old.duplicate(true) if old is Array else []
        items=items.filter(func(x): return x is Dictionary and x.get("name")!=point["name"])
        if items.size()<150:
            items.append(point.duplicate(true))
            var updated:=_saved_pins.duplicate(true)
            updated[_route_city]=items
            var tmp:=PINS_PATH+".tmp"
            var file:=FileAccess.open(tmp,FileAccess.WRITE)
            if file:
                file.store_string(JSON.stringify(updated))
                file.close()
                if DirAccess.rename_absolute(tmp,PINS_PATH)==OK:
                    _saved_pins=updated
                else:
                    fallback_message="已加入本次路线，没能保存为常用地点。"
            else:
                fallback_message="已加入本次路线，没能保存为常用地点。"
        else:
            fallback_message="常用地点已满；新点仅用于本次路线。"
    if not remember or not fallback_message.is_empty():
        _temporary_pins.append(point.duplicate(true))
    add_pin_to_route(point)
    if not fallback_message.is_empty():
        review_status(fallback_message,true)
    elif remember:
        review_status("已加入路线并保存在本机。")
    else:
        review_status("已加入本次路线，未保存为常用地点。")

func _job_status(message:String,error:bool=false) -> void:
    if _op in ["download_pack","place_lookup"] and _regions_popup.visible: region_job_message(message,error)
    elif _op=="local_places":
        if error: _local_places_state.text="本机地图仍可使用；暂时无法显示常用地点。"
        return
    elif _op in ["cross_search","cross_bake","cross_pin_map"] and is_instance_valid(_cross_dialog):
        _cross_dialog.status_message(message,error)
        if _worker_pid==-1 and not _web_busy: _cross_dialog.set_working(false)
    elif review.visible: review_status(message,error)
    else: show_status(message,error)

func _run_job(op:String, extra:Dictionary={}) -> void:
    if _worker_pid != -1 or _web_busy: return
    _op=op
    if OS.has_feature("web"):
        if op == "delete_pack":
            _job_status("网页版不能删除电脑上的地图包。", true)
            return
        _run_job_web(op, extra)
        return
    var worker_root:=OS.get_executable_path().get_base_dir().path_join("runtime")
    var python:=worker_root.path_join("python/pythonw.exe")
    if OS.has_feature("editor") or OS.get_name()=="Linux":
        var demo_root:=OS.get_environment("LIFELOG_DEMO_RUNTIME")
        if not demo_root.is_empty():
            worker_root=demo_root
        else:
            worker_root=ProjectSettings.globalize_path("res://")
        python=OS.get_environment("LIFELOG_PYTHON")
        if python.is_empty(): python="python3"
    elif not FileAccess.file_exists(python):
        _job_status("没有找到随附的运行组件，请完整解压整个 ZIP。",true)
        return
    var job_name := "%d-%d-%08x" % [int(Time.get_unix_time_from_system()), Time.get_ticks_usec(), randi()]
    _job_dir = ProjectSettings.globalize_path("user://bakes/" + job_name).replace("\\", "/")
    var output_dir := _job_dir.path_join("output")
    if DirAccess.make_dir_recursive_absolute(output_dir) != OK:
        _job_status("无法创建回放目录。请检查磁盘空间和当前账户的写入权限。", true)
        return
    var request_path := _job_dir.path_join("request.json")
    var request := FileAccess.open(request_path, FileAccess.WRITE)
    if request == null:
        _job_status("无法写入生成请求。请检查当前账户的写入权限。", true)
        return
    var payload:Dictionary={"region_cache":ProjectSettings.globalize_path("user://map-packs"),"action":op,"duration":_duration,"output_dir":output_dir,"city":_route_city}
    if op in ["preview","bake","bike_plan"]: payload["input"]=_draft
    if op not in ["pin_map","local_map","local_places","place_lookup","download_pack","delete_pack","cross_pin_map","world_build"]: payload["pins"]=_pins_for_city()
    payload.merge(extra,true)
    request.store_string(JSON.stringify(payload))
    request.close()

    var args := PackedStringArray(["-B", "-X", "utf8", "-c", START_WORKER, worker_root, request_path])
    _worker_pid = OS.create_process(python, args)
    if _worker_pid == -1:
        DirAccess.remove_absolute(request_path)
        _job_status("无法启动 Python。请检查 runtime 文件夹或开发环境的 Python 路径。", true)
        return
    _op=op
    set_busy(true)
    _worker_started_msec = Time.get_ticks_msec()
    _elapsed_seconds = 0
    _stage_label = BAKE_STAGES.get(op,"读取本地地图" if op!="bake" else "计算已确认路线")
    _job_status("%s · 已用 0 秒" % _stage_label)
    _worker_timer.start()


# --- 网页版：HTTP 调电脑上的烘焙服务 ---
func _baker_request(method: HTTPClient.Method, path: String, body: String = "") -> Dictionary:
    var http := HTTPRequest.new()
    http.timeout = 30.0
    add_child(http)
    var headers := PackedStringArray(["Authorization: Bearer " + BAKER_TOKEN, "Content-Type: application/json"])
    var err := http.request(BAKER_URL + path, headers, method, body)
    if err != OK:
        http.queue_free()
        return {"code": 0, "body": PackedByteArray()}
    var res: Array = await http.request_completed
    http.queue_free()
    return {"code": int(res[1]), "body": res[3]}

func _run_job_web(op: String, extra: Dictionary) -> void:
    _web_busy = true
    _web_cancelled = false
    set_busy(true)
    _stage_label = BAKE_STAGES.get(op, "读取本地地图" if op != "bake" else "计算已确认路线")
    _job_status("正在连接电脑上的烘焙服务…")
    var health := await _baker_request(HTTPClient.METHOD_GET, "/health")
    if _web_cancelled: return
    if int(health["code"]) != 200:
        _web_busy = false
        set_busy(false)
        _job_status("电脑没在线，暂时生成不了。把电脑开机（烘焙服务会自动启动）后再试。", true)
        return
    var job_name := "%d-%d-%08x" % [int(Time.get_unix_time_from_system()), Time.get_ticks_usec(), randi()]
    _job_dir = ProjectSettings.globalize_path("user://bakes/" + job_name).replace("\\", "/")
    var output_dir := _job_dir.path_join("output")
    if DirAccess.make_dir_recursive_absolute(output_dir) != OK:
        _web_busy = false
        set_busy(false)
        _job_status("无法创建回放目录。", true)
        return
    var payload: Dictionary = {"action": op, "duration": _duration, "city": _route_city}
    if op in ["preview", "bake", "bike_plan"]: payload["input"] = _draft
    if op not in ["pin_map", "local_map", "local_places", "place_lookup", "download_pack", "cross_pin_map"]:
        payload["pins"] = _pins_for_city()
    payload.merge(extra, true)
    var submitted := await _baker_request(HTTPClient.METHOD_POST, "/jobs", JSON.stringify(payload))
    if _web_cancelled: return
    var submitted_data: Variant = JSON.parse_string((submitted["body"] as PackedByteArray).get_string_from_utf8())
    if int(submitted["code"]) != 202 or not submitted_data is Dictionary:
        _web_busy = false
        set_busy(false)
        var msg := "烘焙服务没接受任务，稍后再试。"
        if submitted_data is Dictionary and str(submitted_data.get("message", "")) != "":
            msg = str(submitted_data["message"])
        _job_status(msg, true)
        return
    var job_id := str(submitted_data["job_id"])
    var started := Time.get_ticks_msec()
    while true:
        await get_tree().create_timer(1.0).timeout
        if _web_cancelled: return
        var elapsed := floori(float(Time.get_ticks_msec() - started) / 1000.0)
        if elapsed >= WEB_JOB_TIMEOUT_SECONDS:
            _web_busy = false
            set_busy(false)
            _job_status("生成超过 %d 秒，已停止等待。可缩短路线后再试。" % WEB_JOB_TIMEOUT_SECONDS, true)
            return
        var status := await _baker_request(HTTPClient.METHOD_GET, "/jobs/" + job_id)
        if _web_cancelled: return
        if int(status["code"]) != 200:
            continue
        var data: Variant = JSON.parse_string((status["body"] as PackedByteArray).get_string_from_utf8())
        if not data is Dictionary:
            continue
        if str(data.get("state", "")) == "running":
            var stage: String = BAKE_STAGES.get(data.get("stage"), _stage_label)
            _job_status("%s · 已用 %d 秒" % [stage, elapsed])
            continue
        # done / error：把产物下载进本地 output，再走原有 _finish_worker
        var result: Dictionary = data.get("result", {})
        for rel in data.get("files", []):
            var rel_path := str(rel)
            var target := output_dir.path_join(rel_path)
            DirAccess.make_dir_recursive_absolute(target.get_base_dir())
            var encoded_parts := PackedStringArray()
            for seg in rel_path.split("/"):
                encoded_parts.append(seg.uri_encode())
            var encoded := "/".join(encoded_parts)
            var file_res := await _baker_request(HTTPClient.METHOD_GET, "/jobs/" + job_id + "/files/" + encoded)
            if _web_cancelled: return
            if int(file_res["code"]) == 200:
                var f := FileAccess.open(target, FileAccess.WRITE)
                if f != null:
                    f.store_buffer(file_res["body"])
                    f.close()
        for key in ["log_path", "map_path"]:
            var v := str(result.get(key, ""))
            if v != "" and not v.is_absolute_path():
                result[key] = output_dir.path_join(v)
        _finish_worker(result)
        return


func _check_worker() -> void:
    var result_path := _job_dir.path_join("result.json")
    if FileAccess.file_exists(result_path):
        var result: Variant = JSON.parse_string(FileAccess.get_file_as_string(result_path))
        _finish_worker(result)
        return
    if not OS.is_process_running(_worker_pid):
        var final_result: Variant = JSON.parse_string(FileAccess.get_file_as_string(result_path)) if FileAccess.file_exists(result_path) else null
        _finish_worker(final_result)
        return

    var progress_path := _job_dir.path_join("progress.json")
    var stage := _stage_label
    if FileAccess.file_exists(progress_path):
        var progress: Variant = JSON.parse_string(FileAccess.get_file_as_string(progress_path))
        if progress is Dictionary:
            stage = BAKE_STAGES.get(progress.get("stage"), _stage_label)
    var elapsed := floori(float(Time.get_ticks_msec() - _worker_started_msec) / 1000.0)
    var limit := 600 if _op == "world_build" else BAKE_TIMEOUT_SECONDS
    if elapsed >= limit:
        _stop_worker()
        _clear_worker()
        _job_status("生成超过 %d 秒，已停止。最后一步是「%s」。可缩短路线后再试。" % [limit, stage], true)
    elif elapsed != _elapsed_seconds or stage != _stage_label:
        _elapsed_seconds = elapsed
        _stage_label = stage
        _job_status("%s · 已用 %d 秒" % [_stage_label, _elapsed_seconds])


func _cancel_worker() -> void:
    if _web_busy:
        _web_cancelled = true
        _web_busy = false
        set_busy(false)
        _job_status("已取消任务，可以修改输入后重试。")
        return
    if _worker_pid == -1:
        return
    _stop_worker()
    _clear_worker()
    _job_status("已取消任务，可以修改输入后重试。")


func _stop_worker() -> void:
    if _worker_pid != -1 and OS.is_process_running(_worker_pid):
        OS.kill(_worker_pid)


func _remove_request() -> void:
    var request_path := _job_dir.path_join("request.json")
    if FileAccess.file_exists(request_path):
        DirAccess.remove_absolute(request_path)


func _clear_worker() -> void:
    _worker_timer.stop()
    _worker_pid = -1
    _web_busy = false
    _remove_request()
    set_busy(false)


func _finish_worker(result: Variant) -> void:
    _clear_worker()
    if not result is Dictionary:
        _job_status("生成程序提前退出。请确认 runtime 文件完整后重试。", true)
        return
    if not bool(result.get("ok", false)):
        _job_status(str(result.get("message", "生成失败，请检查输入。")), true)
        return

    if _op=="delete_pack":
        show_deleted_region(str(result.get("deleted_area","")))
        return
    if _op=="world_build":
        var folder := str(result.get("world_dir","")).replace("\\","/")
        if folder == "" or not FileAccess.file_exists(folder.path_join("district.json")):
            _job_status("世界生成不完整，请重试。", true)
            return
        var stats: Dictionary = result.get("stats", {})
        show_status("世界已生成：%d 条步道、%d 栋楼、%d 块画面。" % [int(stats.get("nodes",0)), int(stats.get("buildings",0)), int(result.get("tiles",0))])
        _open_world(folder, {"fresh": true})
        return
    if _op=="download_pack":
        var downloaded: Dictionary=result.get("entry",{}).duplicate()
        downloaded["elevation_status"]=result.get("elevation_status","")
        install_region_result(downloaded,bool(result.get("cached",false)),str(result.get("landcover","osm")))
        return
    if _op=="place_lookup":
        show_region_candidates(result.get("candidates",[]),bool(result.get("cached",false)),str(result.get("search_region","")))
        return
    if _op=="local_places":
        show_local_places(result.get("city",""),result.get("places",[]),bool(result.get("bounded",false)),str(result.get("search_region","")))
        return
    if _op=="preview":
        show_status("")
        show_review(result)
        return
    if _op=="bike_plan":
        _confirm_bicycle(result)
        return
    if _op=="search":
        show_found(result)
        return
    if _op=="cross_search":
        if is_instance_valid(_cross_dialog):
            _cross_dialog.set_working(false)
            _cross_dialog.found(result.get("side",""),result.get("area",""),result.get("query",""),result.get("candidates",[]))
        return
    if _op in ["pin_map","local_map","cross_pin_map"]:
        var map_path:=str(result.get("map_path","")).replace("\\","/").simplify_path()
        if map_path.get_base_dir()!=_job_dir.path_join("output") or not FileAccess.file_exists(map_path):
            _job_status("无法读取地图预览。",true)
            return
        result["map_path"]=map_path
        if _op=="cross_pin_map":
            if is_instance_valid(_cross_dialog):
                _cross_dialog.set_working(false)
                _cross_dialog.show_pin_map(_cross_pin_area,result)
        elif _op=="local_map": show_local_map(result)
        else: show_pin_map(result)
        return
    var path := str(result.get("log_path", "")).replace("\\", "/").simplify_path()
    if path.get_base_dir() != _job_dir.path_join("output") or not FileAccess.file_exists(path):
        show_status("生成的回放文件无法读取。", true)
        return
    _job_status("已生成，返回后可继续调整路线。")
    if _op=="cross_bake" and is_instance_valid(_cross_dialog): _cross_dialog.hide()
    _open_replay(path)


func _exit_tree() -> void:
    if _worker_pid != -1:
        _stop_worker()
        _remove_request()
