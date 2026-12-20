extends Node2D
## Free exploration of one generated district in two co-existing worlds.
## Reads the district tiles + walk graph, drives WorldSim, and owns the only
## clock. Everything the player does is written into the same state the
## headless tests exercise.

signal return_requested

const WorldData = preload("res://scripts/world/world_data.gd")
const WorldSim = preload("res://scripts/world/world_sim.gd")
const Walker = preload("res://scripts/player.gd")
const ReplayHistory = preload("res://scripts/replay_history.gd")

const VIEW := Vector2(1280, 782)
const ZOOM := 2.2
const PLAYER_SPEED := 7.0
const TIME_RATE := 0.5
const ROOM := Rect2(0.0, 0.0, 10.0, 7.0)
const ROOM_SCALE := 62.0

var world_dir := ""
var pack_id := ""
var save_path := ""
var district: Dictionary = {}
var data
var sim
var fresh := true

var _tile_textures: Dictionary = {}
var _player_node: Node2D
var _player_sprite: Node2D
var _npc_actors: Dictionary = {}
var _font: SystemFont
var _hud: CanvasLayer
var _clock_label: Label
var _world_label: Label
var _bag_label: Label
var _prompt_label: Label
var _toast_label: Label
var _log_label: Label
var _toast := ""
var _toast_until := 0.0
var _heading := Vector2.DOWN
var _moving := false
var _anim := 0.0
var _time_mult := 1.0
var _indoor_pos := Vector2(5.0, 5.6)
var _diary_open := false
var _diary_node: Node
var _return_armed := false
var _cam := Vector2.ZERO
var _last_world := -1


func setup(folder: String, options: Dictionary = {}) -> bool:
    world_dir = folder
    data = WorldData.load_dir(folder)
    if data == null:
        return false
    district = data.district
    pack_id = str(district.get("pack_id", ""))
    var saves := ProjectSettings.globalize_path("user://world-saves")
    DirAccess.make_dir_recursive_absolute(saves)
    save_path = saves.path_join(pack_id + ".json")
    var summary: Dictionary = {}
    if FileAccess.file_exists(save_path):
        var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(save_path))
        if parsed is Dictionary and str(parsed.get("digest", "")) == str(district.get("digest", "")) \
                and parsed.get("sim") is Dictionary:
            summary = parsed["sim"]
    if summary.is_empty():
        var opts := options.duplicate(true)
        opts["seed"] = int(opts.get("seed", district.get("seed", 1)))
        sim = WorldSim.create(district, data, opts)
    else:
        sim = WorldSim.from_dict(summary, data)
        fresh = false
    var p: Dictionary = sim.state["player"]
    if str(p.get("indoor", "")) == "home":
        _indoor_pos = Vector2(float(p.get("ix", 5.0)), float(p.get("iy", 5.6)))
    return true


func _ready() -> void:
    texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
    _font = SystemFont.new()
    _font.font_names = PackedStringArray(["Microsoft YaHei UI", "Noto Sans CJK SC", "Segoe UI"])
    _player_node = Node2D.new()
    add_child(_player_node)
    _player_sprite = Walker.new()
    _player_node.add_child(_player_sprite)
    _player_sprite.build(16)
    _player_sprite.apply_avatar({"shirt": "blue", "pants": "black", "skin": "light", "hair": "bob"})
    for npc in sim.state["npcs"]:
        var holder := Node2D.new()
        add_child(holder)
        var sprite := Walker.new()
        holder.add_child(sprite)
        sprite.build(16)
        sprite.apply_avatar(_avatar_for(str(npc["id"])))
        _npc_actors[str(npc["id"])] = {"holder": holder, "sprite": sprite}
    _build_hud()
    _cam = data.project(float(sim.state["player"]["x"]), float(sim.state["player"]["y"]))
    _refresh_hud()


func _avatar_for(id: String) -> Dictionary:
    match id:
        "host": return {"shirt": "red", "pants": "black", "skin": "light", "hair": "bob"}
        "fixer": return {"shirt": "olive", "pants": "blue", "skin": "medium", "hair": "spike"}
        "shooter": return {"shirt": "ochre", "pants": "blue", "skin": "light", "hair": "spike"}
        _: return {"shirt": "plum", "pants": "black", "skin": "medium", "hair": "bob"}


func _build_hud() -> void:
    _hud = CanvasLayer.new()
    add_child(_hud)
    var panel := PanelContainer.new()
    panel.position = Vector2(18, 16)
    panel.size = Vector2(360, 152)
    panel.add_theme_stylebox_override("panel", _box(Color(0.05, 0.09, 0.13, 0.82), 12))
    _hud.add_child(panel)
    var margin := MarginContainer.new()
    margin.add_theme_constant_override("margin_left", 14)
    margin.add_theme_constant_override("margin_right", 14)
    margin.add_theme_constant_override("margin_top", 10)
    margin.add_theme_constant_override("margin_bottom", 10)
    panel.add_child(margin)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 4)
    margin.add_child(column)
    _clock_label = _label("", 18, Color("#ffe294"))
    _world_label = _label("", 16, Color("#b4fffb"))
    _bag_label = _label("", 14, Color("#e8e2cf"))
    column.add_child(_clock_label)
    column.add_child(_world_label)
    column.add_child(_bag_label)

    var bar := HBoxContainer.new()
    bar.position = Vector2(18, 728)
    bar.add_theme_constant_override("separation", 8)
    _hud.add_child(bar)
    bar.add_child(_button("切换世界 Tab", _switch_world))
    bar.add_child(_button("互动 E", _interact))
    bar.add_child(_button("快进到 17:00", _skip_to_evening))
    bar.add_child(_button("存 F5", _save))
    bar.add_child(_button("读 F9", _load))
    bar.add_child(_button("返回启动器 Esc", func(): return_requested.emit()))

    _prompt_label = _label("", 17, Color("#ffffff"))
    _prompt_label.position = Vector2(420, 654)
    _prompt_label.size = Vector2(780, 26)
    _prompt_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _hud.add_child(_prompt_label)

    var log_panel := PanelContainer.new()
    log_panel.position = Vector2(940, 16)
    log_panel.size = Vector2(322, 170)
    log_panel.add_theme_stylebox_override("panel", _box(Color(0.05, 0.09, 0.13, 0.72), 12))
    _hud.add_child(log_panel)
    var log_margin := MarginContainer.new()
    log_margin.add_theme_constant_override("margin_left", 12)
    log_margin.add_theme_constant_override("margin_right", 12)
    log_margin.add_theme_constant_override("margin_top", 8)
    log_margin.add_theme_constant_override("margin_bottom", 8)
    log_panel.add_child(log_margin)
    _log_label = _label("", 13, Color("#e8e2cf"))
    _log_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    log_margin.add_child(_log_label)

    _toast_label = _label("", 18, Color("#ffe294"))
    _toast_label.position = Vector2(340, 96)
    _toast_label.size = Vector2(600, 30)
    _toast_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _hud.add_child(_toast_label)


func _box(color: Color, radius: int) -> StyleBoxFlat:
    var sb := StyleBoxFlat.new()
    sb.bg_color = color
    sb.set_corner_radius_all(radius)
    return sb


func _label(text: String, size: int, color: Color) -> Label:
    var label := Label.new()
    label.text = text
    label.add_theme_font_override("font", _font)
    label.add_theme_font_size_override("font_size", size)
    label.add_theme_color_override("font_color", color)
    return label


func _button(text: String, action: Callable) -> Button:
    var b := Button.new()
    b.text = text
    b.add_theme_font_override("font", _font)
    b.add_theme_font_size_override("font_size", 15)
    b.add_theme_stylebox_override("normal", _box(Color("#243c49"), 10))
    b.add_theme_stylebox_override("hover", _box(Color("#385867"), 10))
    b.add_theme_stylebox_override("pressed", _box(Color("#1b2d37"), 10))
    b.focus_mode = Control.FOCUS_NONE
    b.pressed.connect(action)
    return b


func toast(message: String, seconds: float = 3.5) -> void:
    _toast = message
    _toast_until = Time.get_ticks_msec() / 1000.0 + seconds


# ---- loop -------------------------------------------------------------------
func _process(dt: float) -> void:
    if sim == null or _diary_open:
        return
    if _return_armed:
        _return_armed = false
        if Input.is_key_pressed(KEY_ESCAPE):
            return_requested.emit()
            return
    var indoor := str(sim.state["player"].get("indoor", "")) == "home"
    _moving = false
    if indoor:
        _move_indoor(dt)
    else:
        _move_outdoor(dt)
        sim.tick(dt * TIME_RATE * _time_mult)
    _anim += dt
    _sync_actors(dt)
    if _moving:
        _heading = Vector2.ZERO
    if _toast != "" and Time.get_ticks_msec() / 1000.0 > _toast_until:
        _toast = ""
    _refresh_hud()
    queue_redraw()


func _move_outdoor(dt: float) -> void:
    var dir := Vector2.ZERO
    if Input.is_action_pressed("ui_left") or Input.is_key_pressed(KEY_A):
        dir.x -= 1.0
    if Input.is_action_pressed("ui_right") or Input.is_key_pressed(KEY_D):
        dir.x += 1.0
    if Input.is_action_pressed("ui_up") or Input.is_key_pressed(KEY_W):
        dir.y -= 1.0
    if Input.is_action_pressed("ui_down") or Input.is_key_pressed(KEY_S):
        dir.y += 1.0
    if dir == Vector2.ZERO:
        return
    dir = dir.normalized()
    _moving = true
    _heading = dir
    var world := int(sim.state["world"])
    var step := dir * PLAYER_SPEED * dt
    var px := float(sim.state["player"]["x"])
    var py := float(sim.state["player"]["y"])
    var limit := float(district.get("district", {}).get("half_m", 750.0)) - 2.0
    var nx := clampf(px + step.x, -limit, limit)
    if data.walkable(nx, py, world):
        px = nx
    var ny := clampf(py + step.y, -limit, limit)
    if data.walkable(px, ny, world):
        py = ny
    sim.state["player"]["x"] = px
    sim.state["player"]["y"] = py


func _move_indoor(dt: float) -> void:
    var dir := Vector2.ZERO
    if Input.is_action_pressed("ui_left") or Input.is_key_pressed(KEY_A):
        dir.x -= 1.0
    if Input.is_action_pressed("ui_right") or Input.is_key_pressed(KEY_D):
        dir.x += 1.0
    if Input.is_action_pressed("ui_up") or Input.is_key_pressed(KEY_W):
        dir.y -= 1.0
    if Input.is_action_pressed("ui_down") or Input.is_key_pressed(KEY_S):
        dir.y += 1.0
    if dir == Vector2.ZERO:
        return
    _moving = true
    _heading = dir
    _indoor_pos += dir.normalized() * 3.2 * dt
    _indoor_pos.x = clampf(_indoor_pos.x, ROOM.position.x + 0.4, ROOM.end.x - 0.4)
    _indoor_pos.y = clampf(_indoor_pos.y, ROOM.position.y + 0.4, ROOM.end.y - 0.4)


func _sync_actors(dt: float) -> void:
    var indoor := str(sim.state["player"].get("indoor", "")) == "home"
    if indoor:
        var screen := ROOM.position * ROOM_SCALE + _indoor_pos * ROOM_SCALE + Vector2(120, 40)
        _player_node.position = screen.round()
        _player_node.scale = Vector2(1.5, 1.5)
        _player_sprite.set_walk_state(_heading, _moving)
        for id in _npc_actors:
            _npc_actors[id]["holder"].visible = false
        return
    var px := float(sim.state["player"]["x"])
    var py := float(sim.state["player"]["y"])
    var target: Vector2 = data.project(px, py)
    _cam = _cam.lerp(target, clampf(dt * 10.0, 0.0, 1.0))
    _player_node.position = ((data.project(px, py) - _cam) * ZOOM + VIEW * 0.5).round()
    _player_node.scale = Vector2(ZOOM, ZOOM)
    _player_sprite.set_walk_state(_heading, _moving)
    _player_sprite.visible = true
    for npc in sim.state["npcs"]:
        var id := str(npc["id"])
        if not _npc_actors.has(id):
            continue
        var holder: Node2D = _npc_actors[id]["holder"]
        holder.visible = true
        var np: Vector2 = Vector2(float(npc["pos"][0]), float(npc["pos"][1]))
        holder.position = ((data.project(np.x, np.y) - _cam) * ZOOM + VIEW * 0.5).round()
        holder.scale = Vector2(ZOOM, ZOOM)
        var walking := str(npc["state"]) == "walking"
        var heading := Vector2.DOWN
        if walking and npc["path_i"] < npc["path"].size():
            heading = data.node_xy(int(npc["path"][npc["path_i"]])) - np
        _npc_actors[id]["sprite"].set_walk_state(heading, walking)


func _refresh_hud() -> void:
    var world := int(sim.state["world"])
    _clock_label.text = "%s   ×%.1f" % [sim.clock_text(), _time_mult]
    _world_label.text = "世界：%s" % ("奇幻" if world == WorldData.WORLD_FANTASY else "现实")
    _bag_label.text = "灯芯 %d · 余光 %d · 照片 %d" % [
        int(sim.state["inventory"].get("lamp_core", 0)),
        int(sim.state["inventory"].get("afterglow", 0)),
        sim.state["home"]["photos"].size()]
    _toast_label.text = _toast
    var lines: Array = sim.narrative()
    var tail: Array = []
    for i in range(maxi(0, lines.size() - 6), lines.size()):
        tail.append(str(lines[i]))
    _log_label.text = "\n".join(tail)
    _prompt_label.text = _prompt()


func _prompt() -> String:
    var indoor := str(sim.state["player"].get("indoor", "")) == "home"
    if indoor:
        if _indoor_pos.distance_to(Vector2(2.3, 1.8)) < 1.4:
            return "E：在书桌前打开旧日记回放（不影响游戏进度）"
        if _indoor_pos.distance_to(Vector2(7.4, 1.2)) < 1.4:
            return "E：看看墙上（%s）" % ("已挂照片" if _wall_photo() else "空墙")
        if _indoor_pos.distance_to(Vector2(5.0, 6.3)) < 1.2:
            return "E：出门"
        return "WASD 走动 · 走到书桌、照片墙或门口按 E"
    var near := _near_place()
    match str(near.get("id", "")):
        "home": return "E：回家"
        "plaza": return "E：和阿禾说话（%s）" % _who("host")
        "shop": return "E：和阿远说话（%s）" % _who("fixer")
        "photo": return "E：和小满说话（%s）" % _who("shooter")
    if int(sim.state["world"]) == WorldData.WORLD_FANTASY:
        for lamp in district.get("fantasy", {}).get("lamps", []):
            if _dist_to(float(lamp["x"]), float(lamp["y"])) < 9.0:
                return "E：收走路灯下游动的余光"
        var den: Dictionary = _den()
        if not den.is_empty() and _dist_to(float(den["x"]), float(den["y"])) < 10.0:
            return "E：和街角的灯兽交换（灯芯）"
    return "Tab 切换世界 · E 互动 · 时间 %s" % sim.clock_text()


func _who(npc_id: String) -> String:
    var npc: Dictionary = sim.person(npc_id)
    return "%s · %s" % [npc.get("name", npc_id), npc.get("activity", "")]


func _wall_photo() -> bool:
    return sim.state["home"]["photos"].size() > 0 and bool(sim.state["flags"].get("hung_unique_light", false))


func _dist_to(x: float, y: float) -> float:
    return Vector2(float(sim.state["player"]["x"]), float(sim.state["player"]["y"])).distance_to(Vector2(x, y))


func _near_place() -> Dictionary:
    var best: Dictionary = {}
    var best_d := 9.0
    for id in ["home", "plaza", "shop", "photo"]:
        var place: Dictionary = data.place(id)
        if place.is_empty():
            continue
        var d := _dist_to(float(place["x"]), float(place["y"]))
        if d < best_d:
            best_d = d
            best = place
    return best


func _den() -> Dictionary:
    var dens: Array = district.get("fantasy", {}).get("dens", [])
    return dens[0] if not dens.is_empty() else {}


# ---- input ------------------------------------------------------------------
func _unhandled_input(event: InputEvent) -> void:
    if _diary_open:
        return
    if not (event is InputEventKey) or not event.pressed or event.echo:
        return
    match event.keycode:
        KEY_E, KEY_SPACE:
            _interact()
        KEY_TAB, KEY_Q:
            _switch_world()
        KEY_F5:
            _save()
        KEY_F7:
            _time_mult = [0.5, 1.0, 2.0, 4.0][([0.5, 1.0, 2.0, 4.0].find(_time_mult) + 1) % 4]
            toast("时间流速 ×%.1f" % _time_mult)
        KEY_T:
            _skip_to_evening()
        KEY_F9:
            _load()
        KEY_ESCAPE:
            _return_armed = true
            toast("再按一次 Esc 返回启动器")


func _skip_to_evening() -> void:
    sim.advance(1015.0)
    toast("时间来到 %s" % sim.clock_text())


func _switch_world() -> void:
    var current := int(sim.state["world"])
    var result: Dictionary = sim.switch_world(1 - current)
    if bool(result.get("ok", false)):
        toast("切到了%s%s" % ["奇幻" if 1 - current == WorldData.WORLD_FANTASY else "现实",
            ("　" + str(result["message"])) if str(result.get("message", "")) != "" else ""])
        _save(false)


func _interact() -> void:
    var indoor := str(sim.state["player"].get("indoor", "")) == "home"
    if indoor:
        _interact_indoor()
        return
    var near := _near_place()
    match str(near.get("id", "")):
        "home":
            sim.state["player"]["indoor"] = "home"
            _indoor_pos = Vector2(5.0, 5.6)
            toast("回到了家。书桌在左上角，照片墙在上方。")
            _save(false)
        "plaza":
            _talk("host")
        "shop":
            _talk("fixer")
        "photo":
            _talk("shooter")
            return
    if int(sim.state["world"]) == WorldData.WORLD_FANTASY:
        for lamp in district.get("fantasy", {}).get("lamps", []):
            if _dist_to(float(lamp["x"]), float(lamp["y"])) < 9.0:
                toast(str(sim.collect_afterglow(str(lamp["id"])).get("message", "")))
                return
        var den: Dictionary = _den()
        if not den.is_empty() and _dist_to(float(den["x"]), float(den["y"])) < 10.0:
            toast(str(sim.take_lamp_core("den").get("message", "")))
            return


func _talk(npc_id: String) -> void:
    if npc_id == "host" and int(sim.state["inventory"].get("lamp_core", 0)) > 0 \
            and not bool(sim.state["flags"]["lamp_core_delivered"]) \
            and not bool(sim.state["flags"]["fixer_arrived"]):
        var result: Dictionary = sim.deliver_lamp_core()
        toast(str(result.get("message", "")))
        if bool(result.get("ok", false)):
            _save(false)
        return
    if npc_id == "shooter" and bool(sim.state["flags"].get("photo_gift_ready", false)):
        var gift: Dictionary = sim.claim_photo_gift()
        toast(str(gift.get("message", "")))
        if bool(gift.get("ok", false)):
            _save(false)
        return
    var lines: Array = sim.dialogue_for(npc_id)
    toast("%s：%s" % [str(sim.person(npc_id).get("name", npc_id)), str(lines[0])], 5.0)


func _interact_indoor() -> void:
    if _indoor_pos.distance_to(Vector2(2.3, 1.8)) < 1.4:
        _open_diary()
        return
    if _indoor_pos.distance_to(Vector2(7.4, 1.2)) < 1.4:
        if _wall_photo():
            toast("墙上挂着你和小满拍的那张光影照片。")
        elif sim.state["home"]["photos"].has("unique_light"):
            var hung: Dictionary = sim.hang_photo("unique_light")
            toast(str(hung.get("message", "")))
            _save(false)
        else:
            toast("墙还空着。照片可以从小满那里得到。")
        return
    if _indoor_pos.distance_to(Vector2(5.0, 6.3)) < 1.2:
        sim.state["player"]["indoor"] = ""
        var home: Vector2 = data.place_xy("home")
        sim.state["player"]["x"] = home.x
        sim.state["player"]["y"] = home.y
        toast("出门了。")
        _save(false)


# ---- diary replay from the desk --------------------------------------------
func _open_diary() -> void:
    var scan: Dictionary = ReplayHistory.scan()
    if scan["entries"].is_empty():
        toast("还没有旧日记回放。在启动器里生成一条路线回放后再来看。", 4.0)
        return
    var entry: Dictionary = scan["entries"][0]
    var scene_path := "res://scenes/diary_replay.tscn"
    if str(entry["path"]).get_file() == "travel.json":
        scene_path = "res://scripts/travel_replay.gd"
    var node: Node
    if scene_path.ends_with(".tscn"):
        node = load(scene_path).instantiate()
    else:
        node = load(scene_path).new()
    node.set("replay_path", entry["path"])
    node.connect("return_requested", _close_diary)
    _diary_node = node
    _diary_open = true
    _hud.visible = false
    add_child(node)
    toast("正在回放旧日记……按 Esc 返回家里")


func _close_diary() -> void:
    if is_instance_valid(_diary_node):
        _diary_node.queue_free()
    _diary_node = null
    _diary_open = false
    _hud.visible = true
    toast("合上日记，回到家里。游戏进度没有改变。")


# ---- persistence ------------------------------------------------------------
func _save(announce: bool = true) -> void:
    if sim == null:
        return
    sim.state["player"]["ix"] = _indoor_pos.x
    sim.state["player"]["iy"] = _indoor_pos.y
    var payload := {"version": 1, "pack_id": pack_id, "digest": str(district.get("digest", "")),
                    "saved_at": int(Time.get_unix_time_from_system()), "sim": sim.to_dict()}
    var temporary := save_path + ".tmp"
    var file := FileAccess.open(temporary, FileAccess.WRITE)
    if file == null:
        toast("存档写入失败。")
        return
    file.store_string(JSON.stringify(payload))
    file.close()
    var err := DirAccess.rename_absolute(temporary, save_path)
    if announce:
        toast("已存档。" if err == OK else "存档替换失败，保留了上一份存档。")


func _load() -> void:
    if not FileAccess.file_exists(save_path):
        toast("还没有存档。")
        return
    var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(save_path))
    if not (parsed is Dictionary) or not (parsed.get("sim") is Dictionary):
        toast("存档损坏，继续使用当前进度。")
        return
    if str(parsed.get("digest", "")) != str(district.get("digest", "")):
        toast("这份存档来自另一版地图，无法读取。")
        return
    sim = WorldSim.from_dict(parsed["sim"], data)
    var p: Dictionary = sim.state["player"]
    _indoor_pos = Vector2(float(p.get("ix", 5.0)), float(p.get("iy", 5.6)))
    _cam = data.project(float(p["x"]), float(p["y"]))
    toast("已读档：%s" % sim.clock_text())


# ---- drawing ----------------------------------------------------------------
func _tile_texture(item: Dictionary, key: String) -> Texture2D:
    var cache_key := "%s_%s" % [str(item["id"]), key]
    if _tile_textures.has(cache_key):
        return _tile_textures[cache_key]
    var path := world_dir.path_join(str(item[key]))
    var image := Image.new()
    var texture: Texture2D = null
    if FileAccess.file_exists(path) and image.load_png_from_buffer(FileAccess.get_file_as_bytes(path)) == OK:
        texture = ImageTexture.create_from_image(image)
    _tile_textures[cache_key] = texture
    return texture


func _draw() -> void:
    if sim == null or _diary_open:
        return
    draw_rect(Rect2(Vector2.ZERO, VIEW), Color("#101b26"))
    if str(sim.state["player"].get("indoor", "")) == "home":
        _draw_room()
        return
    var world := int(sim.state["world"])
    var half := VIEW / (2.0 * ZOOM)
    var left := _cam.x - half.x
    var right := _cam.x + half.x
    var top := _cam.y - half.y
    var bottom := _cam.y + half.y
    var offset := VIEW * 0.5 - _cam * ZOOM
    for item in data.tiles:
        var x0 := float(item["x0"])
        var y0 := float(item["y0"])
        var w := float(item["w"])
        var h := float(item["h"])
        if x0 + w < left or x0 > right or y0 + h < top or y0 > bottom:
            continue
        var rect := Rect2((x0 - _cam.x) * ZOOM + VIEW.x * 0.5, (y0 - _cam.y) * ZOOM + VIEW.y * 0.5, w * ZOOM, h * ZOOM)
        var ground: Texture2D = _tile_texture(item, "ground")
        var front: Texture2D = _tile_texture(item, "front")
        if ground != null:
            draw_texture_rect(ground, rect, false)
        if front != null:
            draw_texture_rect(front, rect, false, Color(1, 1, 1, 0.92 if world == 0 else 0.75))
    if world == WorldData.WORLD_FANTASY:
        _draw_fantasy(offset)
    _draw_markers(offset)
    if world == WorldData.WORLD_FANTASY:
        draw_rect(Rect2(Vector2.ZERO, VIEW), Color(0.16, 0.22, 0.55, 0.20))
    if world == WorldData.WORLD_FANTASY:
        draw_rect(Rect2(0, 0, 1280, 3), Color("#7d8cff"))
    else:
        draw_rect(Rect2(0, 0, 1280, 3), Color("#ffe294"))


func _screen(world_px: Vector2, offset: Vector2) -> Vector2:
    return (world_px * ZOOM + offset).round()


func _draw_room() -> void:
    draw_rect(Rect2(Vector2.ZERO, VIEW), Color("#1d2a28"))
    var base := ROOM.position * ROOM_SCALE + Vector2(300, 120)
    var size := ROOM.size * ROOM_SCALE
    draw_rect(Rect2(base, size), Color("#c8b48c"))
    for x in range(int(ROOM.size.x)):
        draw_line(base + Vector2(x * ROOM_SCALE, 0), base + Vector2(x * ROOM_SCALE, size.y), Color("#b9a67f"), 1.0)
    for y in range(int(ROOM.size.y)):
        draw_line(base + Vector2(0, y * ROOM_SCALE), base + Vector2(size.x, y * ROOM_SCALE), Color("#b9a67f"), 1.0)
    # Walls
    draw_rect(Rect2(base + Vector2(-10, -14), Vector2(size.x + 20, 14)), Color("#8f8267"))
    draw_rect(Rect2(base + Vector2(-10, -14), Vector2(14, size.y + 14)), Color("#8f8267"))
    # Desk with the diary
    var desk := Rect2(base + Vector2(1.3, 1.1) * ROOM_SCALE, Vector2(2.2, 1.2) * ROOM_SCALE)
    draw_rect(desk, Color("#9a6b4a"))
    draw_rect(Rect2(desk.position + Vector2(10, 12), Vector2(38, 28)), Color("#f1e6c8"))
    draw_string(_font, desk.position + Vector2(14, 58), "书桌 · 日记", HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Color("#3b2c1e"))
    # Photo wall
    var wall := Rect2(base + Vector2(6.2, 0.25) * ROOM_SCALE, Vector2(2.6, 1.5) * ROOM_SCALE)
    draw_rect(wall, Color("#6f6350"))
    if _wall_photo():
        draw_rect(Rect2(wall.position + Vector2(10, 10), wall.size - Vector2(20, 20)), Color("#ffd98a"))
        draw_rect(Rect2(wall.position + Vector2(22, 24), wall.size - Vector2(46, 44)), Color("#8a6d3b"))
    else:
        draw_rect(Rect2(wall.position + Vector2(12, 12), wall.size - Vector2(24, 24)), Color("#4d4436"))
    draw_string(_font, wall.position + Vector2(4, wall.size.y + 18), "照片墙", HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Color("#f0e6cc"))
    # Door
    var door := Rect2(base + Vector2(4.4, 6.2) * ROOM_SCALE, Vector2(1.2, 0.7) * ROOM_SCALE)
    draw_rect(door, Color("#5b4a36"))
    draw_string(_font, door.position + Vector2(-6, 44), "门口 · 出门", HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Color("#f0e6cc"))
    draw_string(_font, Vector2(430, 96), "家 · 书桌、照片墙和门口", HORIZONTAL_ALIGNMENT_LEFT, -1, 22, Color("#ffe294"))
    # Indoor actor marker
    var spot := ROOM.position * ROOM_SCALE + _indoor_pos * ROOM_SCALE + Vector2(120, 40)
    draw_circle(spot, 9.0, Color("#ffe294"))


func _draw_fantasy(offset: Vector2) -> void:
    var fantasy_data: Dictionary = district.get("fantasy", {})
    # Floating bridge planks
    for bridge in fantasy_data.get("bridges", []):
        var pts: Array = bridge["points"]
        if pts.size() < 2:
            continue
        var a: Vector2 = data.project(float(pts[0][0]), float(pts[0][1]))
        var b: Vector2 = data.project(float(pts[1][0]), float(pts[1][1]))
        var steps := int(a.distance_to(b) / 2.0)
        for i in range(steps + 1):
            var t := float(i) / maxf(1.0, float(steps))
            var p := _screen(a.lerp(b, t), offset)
            var wobble := sin(_anim * 1.8 + i * 0.5) * 2.0
            draw_rect(Rect2(p + Vector2(-6, -3 + wobble), Vector2(12, 6)), Color("#9fb7ff"))
            draw_rect(Rect2(p + Vector2(-5, -1 + wobble), Vector2(10, 2)), Color("#dbe6ff"))
    # Street lamps + drifting light fish
    for lamp in fantasy_data.get("lamps", []):
        var lp: Vector2 = data.project(float(lamp["x"]), float(lamp["y"]))
        var s: Vector2 = _screen(lp, offset)
        if s.x < -80 or s.x > VIEW.x + 80 or s.y < -80 or s.y > VIEW.y + 80:
            continue
        draw_circle(s + Vector2(0, -10), 26.0, Color(1.0, 0.85, 0.45, 0.16))
        draw_circle(s + Vector2(0, -12), 5.0, Color("#ffe9a8"))
        var taken: bool = bool(sim.state["settled"].get("afterglow:" + str(lamp["id"]), false))
        if not taken:
            for k in range(3):
                var angle := _anim * 0.9 + k * 2.1 + float(lamp["x"]) * 0.01
                var fish := s + Vector2(cos(angle) * 22.0, -16.0 + sin(angle * 1.7) * 9.0)
                draw_circle(fish, 3.2, Color("#ffe9a8"))
                draw_circle(fish + Vector2(4.0, 0), 1.8, Color(1.0, 0.95, 0.7, 0.8))
    # Signboards turn into swimming light fish
    for sign in fantasy_data.get("signs", []):
        var sp: Vector2 = data.project(float(sign["x"]), float(sign["y"]))
        var s: Vector2 = _screen(sp, offset)
        if s.x < -60 or s.x > VIEW.x + 60 or s.y < -60 or s.y > VIEW.y + 60:
            continue
        var drift := Vector2(sin(_anim * 0.8 + float(sign["x"]) * 0.02) * 12.0, cos(_anim * 0.6) * 6.0 - 18.0)
        draw_circle(s + drift, 5.0, Color(0.55, 0.95, 1.0, 0.75))
        draw_circle(s + drift + Vector2(7, 0), 2.5, Color(0.75, 1.0, 1.0, 0.7))
        var label := str(sign.get("name", ""))
        if label != "" and s.x > 60 and s.x < VIEW.x - 60:
            draw_string(_font, s + drift + Vector2(-30, -12), label, HORIZONTAL_ALIGNMENT_LEFT, -1, 11, Color(0.75, 0.95, 1.0, 0.75))
    # The lamp beast's corner
    var den: Dictionary = _den()
    if not den.is_empty():
        var dp: Vector2 = data.project(float(den["x"]), float(den["y"]))
        var s: Vector2 = _screen(dp, offset)
        if s.x > -80 and s.x < VIEW.x + 80 and s.y > -80 and s.y < VIEW.y + 80:
            var pulse := 1.0 + sin(_anim * 2.4) * 0.12
            draw_circle(s, 16.0 * pulse, Color(1.0, 0.72, 0.35, 0.28))
            draw_circle(s, 8.0, Color("#ffcf7a"))
            draw_circle(s + Vector2(-3, -2), 2.0, Color("#2b1c10"))
            draw_circle(s + Vector2(3, -2), 2.0, Color("#2b1c10"))
            draw_string(_font, s + Vector2(-40, 28), "灯兽的街角", HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Color("#ffe9a8"))


func _draw_markers(offset: Vector2) -> void:
    for id in ["home", "junction", "plaza", "shop", "photo"]:
        var place: Dictionary = data.place(id)
        if place.is_empty():
            continue
        var p: Vector2 = _screen(data.project(float(place["x"]), float(place["y"])), offset)
        if p.x < -60 or p.x > VIEW.x + 60 or p.y < -30 or p.y > VIEW.y + 30:
            continue
        var title := str(place.get("name", id))
        if id == "home":
            title = "家"
        var width := _font.get_string_size(title, HORIZONTAL_ALIGNMENT_LEFT, -1, 13).x
        draw_rect(Rect2(p + Vector2(-width * 0.5 - 5, -30), Vector2(width + 10, 18)), Color(0.06, 0.11, 0.15, 0.86))
        draw_string(_font, p + Vector2(-width * 0.5, -16), title, HORIZONTAL_ALIGNMENT_LEFT, -1, 13, Color("#ffe294"))
        draw_circle(p + Vector2(0, -6), 2.6, Color("#ffe294"))
    if int(sim.state["world"]) != WorldData.WORLD_FANTASY:
        for npc in sim.state["npcs"]:
            var id := str(npc["id"])
            if not _npc_actors.has(id) or not _npc_actors[id]["holder"].visible:
                continue
            var np: Vector2 = Vector2(float(npc["pos"][0]), float(npc["pos"][1]))
            var p: Vector2 = _screen(data.project(np.x, np.y), offset)
            if p.x < -60 or p.x > VIEW.x + 60 or p.y < -30 or p.y > VIEW.y + 30:
                continue
            var title := "%s·%s" % [str(npc["name"]), str(npc["activity"])]
            var width := _font.get_string_size(title, HORIZONTAL_ALIGNMENT_LEFT, -1, 12).x
            draw_rect(Rect2(p + Vector2(-width * 0.5 - 5, -68), Vector2(width + 10, 17)), Color(0.06, 0.11, 0.15, 0.86))
            draw_string(_font, p + Vector2(-width * 0.5, -55), title, HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Color("#d9f2e0"))
