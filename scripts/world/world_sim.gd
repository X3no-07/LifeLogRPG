extends RefCounted
## The living district: one clock, persistent residents, a time-ordered event
## queue, memories and relationships. Runs headless for tests and drives the
## exploration scene. Everything in `state` is plain JSON.

const WorldData = preload("res://scripts/world/world_data.gd")

const MINUTE := 1.0
const DAY := 1440.0
const NPC_SPEED_M_PER_MIN := 42.0   # ~0.7 m/s, a strolling pace
const START_MIN := 960.0            # day 0, 16:00
const LAMP_BREAKS := 1020.0         # 17:00
const SCREENING_TIME := 1140.0      # 19:00
const NEXT_DAY := 1980.0            # day 1, 09:00

const FACT_LAMP_BROKEN := "lamp_broken"
const FACT_LAMP_FIXED := "lamp_fixed"
const FACT_FIXER_CALLED := "fixer_called"
const FACT_SCREENING := "screening"
const FACT_EXHIBITION := "exhibition"
const FACT_PLAYER_CORE := "player_core"

var data: WorldData
var state: Dictionary = {}
var data_res: WorldData


static func create(district: Dictionary, world_data: WorldData, options: Dictionary = {}) -> RefCounted:
    var sim = load("res://scripts/world/world_sim.gd").new()
    sim.data = world_data
    sim.data_res = world_data
    sim.state = sim._fresh_state(district, world_data, options)
    return sim


func _fresh_state(district: Dictionary, wd: WorldData, options: Dictionary) -> Dictionary:
    var seed_value := int(options.get("seed", district.get("seed", 1)))
    var start := float(options.get("start_min", START_MIN))
    var initial: Dictionary = options.get("initial", {})
    var home_xy := wd.place_xy("home")
    var npcs: Array = []
    for entry in district.get("npcs", []):
        var p: Dictionary = entry.get("personality", {})
        var personality := {
            "warmth": float(p.get("warmth", 0.6)), "keep_promises": float(p.get("keep_promises", 0.6)),
            "patience": float(p.get("patience", 0.5)), "ambition": float(p.get("ambition", 0.4)),
        }
        if initial.get("personality", {}).has(entry["id"]):
            for key in initial["personality"][entry["id"]]:
                personality[key] = float(initial["personality"][entry["id"]][key])
        var home_idx: int = int(wd.node_index.get(str(entry.get("home", "")), -1))
        var work_idx: int = int(wd.node_index.get(str(entry.get("work", "")), -1))
        # Residents start the day where their work is, so the street is alive
        # from the first frame.
        var start_idx := work_idx if work_idx >= 0 else home_idx
        if start_idx < 0:
            start_idx = 0
        var relations := {}
        for other in district.get("npcs", []):
            if other["id"] == entry["id"]:
                continue
            relations[other["id"]] = {"trust": 0.65, "familiarity": 0.5, "favor": 0.0}
        npcs.append({
            "id": entry["id"], "role": entry.get("role", ""), "name": entry.get("name", entry["id"]),
            "title": entry.get("title", ""), "home_node": home_idx, "work_node": work_idx,
            "personality": personality, "relations": relations,
            "pos": [wd.node_xy(start_idx).x, wd.node_xy(start_idx).y], "node": start_idx,
            "path": [], "path_i": 0, "state": "idle", "activity": "在家",
            "memory": [],
        })
    var st: Dictionary = {
        "version": 1, "seed": seed_value, "time": start, "world": WorldData.WORLD_REAL,
        "player": {"x": home_xy.x, "y": home_xy.y, "indoor": "home"},
        "inventory": {"lamp_core": 0, "afterglow": 0},
        "flags": {"lamp_broken": false, "lamp_fixed": false, "fixer_called": false,
                  "fixer_departed": false, "fixer_arrived": false, "fixer_cancelled": false,
                  "screening": "", "exhibition": false, "unique_light_photo": false,
                  "photo_gift_ready": false, "wall_exhibition_photo": false,
                  "prefer_fixer_for_repairs": false, "future_invite": "screening",
                  "lamp_core_delivered": false},
        "npcs": npcs, "queue": [], "settled": {}, "log": [], "home": {"photos": []},
    }
    # A prior broken promise: 阿禾 no longer trusts 阿远 to keep his word.
    if initial.get("promise_broken", false):
        _person(st, "host").relations["fixer"].trust = 0.28
        _person(st, "fixer").relations["host"].favor = -0.3
        _add_memory(_person(st, "host"), "promise_broken", "阿远上次答应了却没来，失约了。",
                    "集市", "阿远", 0.85, true, initial.get("broken_promise_time", start - 2880.0))
    if options.get("start_min", START_MIN) <= LAMP_BREAKS + 5:
        st["queue"].append({"id": "lamp_breaks", "at": LAMP_BREAKS, "kind": "lamp_breaks"})
    return st


# ---- helpers ---------------------------------------------------------------
static func _person(s: Dictionary, id: String) -> Dictionary:
    for npc in s["npcs"]:
        if npc["id"] == id:
            return npc
    return {}


static func _add_memory(npc: Dictionary, id: String, text: String, place: String,
                        about: String, weight: float, witnessed: bool, at: float) -> void:
    for m in npc["memory"]:
        if m["id"] == id:
            return
    npc["memory"].append({"id": id, "text": text, "place": place, "about": about,
                          "weight": weight, "witnessed": witnessed, "at": at})


static func _note(s: Dictionary, text: String) -> void:
    var t := float(s["time"])
    var stamp := "%02d:%02d" % [int(fmod(t, DAY) / 60.0), int(fmod(t, 60.0))]
    var day := int(t / DAY) + 1
    s["log"].append({"t": t, "day": day, "stamp": stamp, "text": text})


func person(id: String) -> Dictionary:
    return _person(state, id)


func knows(npc_id: String, fact: String) -> bool:
    var npc := person(npc_id)
    for m in npc.get("memory", []):
        if m["id"] == fact:
            return true
    return false


func queue_trigger(id: String, at: float, kind: String = "", extra: Dictionary = {}) -> void:
    if state["settled"].has(id) or has_event(id):
        return
    var ev := {"id": id, "at": at, "kind": kind if kind != "" else id}
    ev.merge(extra, true)
    state["queue"].append(ev)
    state["queue"].sort_custom(func(a, b): return float(a["at"]) < float(b["at"]))


func has_event(id: String) -> bool:
    for ev in state["queue"]:
        if ev["id"] == id:
            return true
    return false


func clock_text() -> String:
    var t := float(state["time"])
    return "第%d天 %02d:%02d" % [int(t / DAY) + 1, int(fmod(t, DAY) / 60.0), int(fmod(t, 60.0))]


func day() -> int:
    return int(float(state["time"]) / DAY) + 1


# ---- clock -----------------------------------------------------------------
func advance(to_min: float) -> void:
    var target := maxf(to_min, float(state["time"]))
    while float(state["time"]) < target - 0.0001:
        var step := minf(1.0, target - float(state["time"]))
        state["time"] = float(state["time"]) + step
        _move_npcs(step)
        _drain_due()


func tick(delta_min: float) -> void:
    advance(float(state["time"]) + delta_min)


func _drain_due() -> void:
    var changed := true
    while changed:
        changed = false
        var now := float(state["time"])
        var due: Array = []
        for ev in state["queue"]:
            if float(ev["at"]) <= now + 0.0001:
                due.append(ev)
        if due.is_empty():
            break
        due.sort_custom(func(a, b): return float(a["at"]) < float(b["at"]))
        for ev in due:
            state["queue"].erase(ev)
            if state["settled"].has(ev["id"]):
                continue
            state["settled"][ev["id"]] = true
            _handle(ev)
            changed = true


func _move_npcs(step: float) -> void:
    for npc in state["npcs"]:
        if npc["state"] != "walking" or npc["path"].is_empty():
            continue
        var budget := NPC_SPEED_M_PER_MIN * step
        while budget > 0.0 and npc["path_i"] < npc["path"].size():
            var target_idx: int = int(npc["path"][npc["path_i"]])
            var target := data.node_xy(target_idx)
            var here := Vector2(float(npc["pos"][0]), float(npc["pos"][1]))
            var dist := here.distance_to(target)
            if dist <= budget:
                budget -= dist
                npc["pos"] = [target.x, target.y]
                npc["node"] = target_idx
                npc["path_i"] += 1
            else:
                var moved := here.move_toward(target, budget)
                npc["pos"] = [moved.x, moved.y]
                budget = 0.0
        if npc["path_i"] >= npc["path"].size():
            npc["path"] = []
            npc["path_i"] = 0
            npc["state"] = "idle"


func _send(npc: Dictionary, to_node: int, activity: String) -> float:
    """Start walking; returns the arrival time in game minutes."""
    var from_idx: int = int(npc["node"])
    var path: Array = data.shortest_path(from_idx, to_node)
    if path.is_empty():
        path = [from_idx, to_node]
    var metres := 0.0
    for i in range(path.size() - 1):
        metres += data.node_xy(int(path[i])).distance_to(data.node_xy(int(path[i + 1])))
    npc["path"] = path
    npc["path_i"] = 1 if path.size() > 1 else 0
    npc["state"] = "walking"
    npc["activity"] = activity
    var minutes := maxf(0.5, metres / NPC_SPEED_M_PER_MIN)
    return float(state["time"]) + minutes


# ---- story -----------------------------------------------------------------
func _handle(ev: Dictionary) -> void:
    match str(ev["kind"]):
        "lamp_breaks":
            _lamp_breaks()
        "host_asks_fixer":
            _host_asks_fixer()
        "fixer_decides":
            _fixer_decides()
        "fixer_arrives":
            _fixer_arrives()
        "screening_start":
            _screening_start(ev)
        "exhibition_start":
            _exhibition_start()
        "lamp_installed":
            _lamp_installed()
        "next_day":
            _next_day()


func _travel_minutes(npc: Dictionary, to_node: int) -> float:
    var path: Array = data.shortest_path(int(npc["node"]), to_node)
    var metres := 0.0
    for i in range(path.size() - 1):
        metres += data.node_xy(int(path[i])).distance_to(data.node_xy(int(path[i + 1])))
    return maxf(1.0, metres / NPC_SPEED_M_PER_MIN)


func _lamp_breaks() -> void:
    var host := person("host")
    var plaza := data.place("plaza")
    state["flags"]["lamp_broken"] = true
    _add_memory(host, FACT_LAMP_BROKEN, "放映机的灯坏了。", plaza.get("name", "放映点"),
                "放映机", 0.7, true, float(state["time"]))
    _note(state, "阿禾发现放映机的灯坏了。")
    host["activity"] = "检查放映机"
    # The host decides at once whether to ask the repairer for help.
    queue_trigger("host_asks_fixer", float(state["time"]) + 2.0)


func _host_will_ask() -> bool:
    var host := person("host")
    var trust := float(host["relations"].get("fixer", {}).get("trust", 0.5))
    var broke := knows("host", "promise_broken")
    if broke and trust < 0.45:
        return false
    return trust >= 0.35 and float(host["personality"]["patience"]) >= 0.2


func _host_asks_fixer() -> void:
    if bool(state["flags"]["lamp_core_delivered"]):
        return
    var host := person("host")
    if _host_will_ask():
        state["flags"]["fixer_called"] = true
        _add_memory(host, FACT_FIXER_CALLED, "向阿远求助借备用灯。", "放映点", "阿远", 0.6, true, float(state["time"]))
        _note(state, "阿禾向阿远求助，想借他的备用灯。")
        var fixer := person("fixer")
        state["flags"]["fixer_travel_min"] = _travel_minutes(fixer, data.node_of("plaza"))
        # The repairer makes up his own mind after hearing the request.
        queue_trigger("fixer_decides", float(state["time"]) + 1.0)
    else:
        _choose_exhibition("阿禾不想再等阿远，改办照片展。")


func _fixer_decides() -> void:
    var fixer := person("fixer")
    var trust_host := float(fixer["relations"].get("host", {}).get("trust", 0.5))
    var warmth := float(fixer["personality"]["warmth"])
    var keep := float(fixer["personality"]["keep_promises"])
    var travel := float(state["flags"].get("fixer_travel_min", 8.0))
    if bool(state["flags"]["fixer_cancelled"]):
        return
    if warmth >= 0.55 and trust_host >= 0.35:
        # Drop the old work order, lend the lamp right away.
        state["flags"]["fixer_departed"] = true
        state["flags"]["fixer_plan"] = "now"
        _add_memory(fixer, "dropped_job", "放下手头的活，先去给阿禾送灯。", "修理铺", "阿禾", 0.6, true, float(state["time"]))
        _note(state, "阿远放下手头的活，带上备用灯出发了。")
        _send(fixer, data.node_of("plaza"), "赶去放映点")
        queue_trigger("fixer_arrives", float(state["time"]) + travel, "fixer_arrives")
    elif keep >= 0.6:
        # Finish the promised job first: the lamp will arrive late.
        state["flags"]["fixer_plan"] = "late"
        state["flags"]["fixer_departed"] = true
        _note(state, "阿远决定先做完答应别人的活，再来送灯，会晚到。")
        _send(fixer, data.node_of("plaza"), "做完手上的活再送灯")
        queue_trigger("fixer_arrives", float(state["time"]) + 78.0 + travel, "fixer_arrives")
    else:
        state["flags"]["fixer_plan"] = "decline"
        _add_memory(fixer, "declined", "没有答应去送灯。", "修理铺", "阿禾", 0.5, true, float(state["time"]))
        _note(state, "阿远没有答应，继续做自己的事。")
        _choose_exhibition("阿远没来，阿禾改办照片展。")


func _fixer_arrives() -> void:
    if bool(state["flags"]["fixer_cancelled"]) or bool(state["flags"]["lamp_core_delivered"]):
        return
    var fixer := person("fixer")
    var host := person("host")
    state["flags"]["fixer_arrived"] = true
    fixer["state"] = "idle"
    fixer["pos"] = [data.place_xy("plaza").x, data.place_xy("plaza").y]
    fixer["node"] = data.node_of("plaza")
    fixer["activity"] = "送来备用灯"
    var late := str(state["flags"].get("fixer_plan", "now")) == "late"
    if late and float(state["time"]) > SCREENING_TIME - 20.0:
        _note(state, "阿远赶到时已经来不及开场。")
        _choose_exhibition("灯来得太晚，改办照片展。")
        return
    state["flags"]["lamp_fixed"] = true
    _add_memory(host, FACT_LAMP_FIXED, "阿远借来了备用灯，放映能照常进行。", "放映点", "阿远", 0.9, true, float(state["time"]))
    _add_memory(fixer, FACT_LAMP_FIXED, "把备用灯借给了阿禾。", "放映点", "阿禾", 0.8, true, float(state["time"]))
    host["relations"]["fixer"].trust = minf(1.0, float(host["relations"]["fixer"].trust) + 0.12)
    host["relations"]["fixer"].favor = float(host["relations"]["fixer"].favor) - 1.0
    fixer["relations"]["host"].favor = float(fixer["relations"]["host"].favor) + 1.0
    _note(state, "阿远把备用灯送到了，19:00 可以开场。" if not late else "阿远送到灯，开场会晚一些。")
    queue_trigger("screening_start", SCREENING_TIME, "screening_start", {"late": late})


func _screening_start(ev: Dictionary = {}) -> void:
    var late := bool(ev.get("late", false))
    state["flags"]["screening"] = "late" if late else "on_time"
    var host := person("host")
    var fixer := person("fixer")
    var shooter := person("shooter")
    _add_memory(host, FACT_SCREENING, "露天电影开场了。", "放映点", "", 0.8, true, float(state["time"]))
    _add_memory(fixer, FACT_SCREENING, "露天电影放起来了。", "放映点", "", 0.5, true, float(state["time"]))
    _add_memory(shooter, FACT_SCREENING, "拍到了放映的光影。", "放映点", "", 0.5, true, float(state["time"]))
    if bool(state["flags"]["unique_light_photo"]) and not bool(state["flags"].get("unique_photo_noted", false)):
        state["flags"]["unique_photo_noted"] = true
        _note(state, "小满拍下了灯芯映出的独特光影。")
    _note(state, "露天电影开场，街坊都来了。")
    queue_trigger("next_day", NEXT_DAY)


func _choose_exhibition(reason: String) -> void:
    if bool(state["flags"]["exhibition"]) or str(state["flags"]["screening"]) != "":
        return
    state["flags"]["exhibition"] = true
    var host := person("host")
    var shooter := person("shooter")
    _note(state, reason)
    _add_memory(host, FACT_EXHIBITION, "改办了路边照片展。", "放映点", "", 0.7, true, float(state["time"]))
    # 小满 volunteers to bring the display boards.
    shooter["activity"] = "搬展板"
    _add_memory(shooter, "brought_boards", "主动搬来展板，帮阿禾办照片展。", "放映点", "阿禾", 0.7, true, float(state["time"]))
    _note(state, "小满主动搬来展板。")
    queue_trigger("exhibition_start", SCREENING_TIME, "exhibition_start")
    queue_trigger("next_day", NEXT_DAY)


func _exhibition_start() -> void:
    var host := person("host")
    var shooter := person("shooter")
    state["flags"]["wall_exhibition_photo"] = true
    state["flags"]["future_invite"] = "photo_exhibition"
    _add_memory(host, "exhibition_night", "和小满一起办成了照片展。", "放映点", "小满", 0.8, true, float(state["time"]))
    _add_memory(shooter, "exhibition_night", "和阿禾一起办成了照片展。", "放映点", "阿禾", 0.8, true, float(state["time"]))
    host["relations"]["shooter"].familiarity = minf(1.0, float(host["relations"]["shooter"].familiarity) + 0.2)
    shooter["relations"]["host"].familiarity = minf(1.0, float(shooter["relations"]["host"].familiarity) + 0.2)
    _note(state, "路边照片展开幕了。")


## Player brings the lamp core before the repairer departs.
func deliver_lamp_core() -> Dictionary:
    if int(state["inventory"].get("lamp_core", 0)) <= 0:
        return {"ok": false, "message": "你还没有灯芯。"}
    if bool(state["flags"]["lamp_core_delivered"]):
        return {"ok": false, "message": "灯芯已经装上了。"}
    if bool(state["flags"]["fixer_cancelled"]) or bool(state["flags"]["exhibition"]):
        return {"ok": false, "message": "已经来不及了。"}
    state["inventory"]["lamp_core"] = int(state["inventory"]["lamp_core"]) - 1
    state["flags"]["lamp_core_delivered"] = true
    var host := person("host")
    _add_memory(host, FACT_PLAYER_CORE, "你送来了灯芯，放映机修好了。", "放映点", "玩家", 0.9, true, float(state["time"]))
    _note(state, "你把灯芯交给了阿禾。")
    _lamp_installed()
    return {"ok": true, "message": "阿禾装上灯芯——放映机亮了。"}


func _lamp_installed() -> void:
    var host := person("host")
    var fixer := person("fixer")
    state["flags"]["lamp_fixed"] = true
    if not bool(state["flags"]["fixer_arrived"]):
        state["flags"]["fixer_cancelled"] = true
        _note(state, "阿禾通知阿远不用来了，他可以继续手上的工作。")
        if fixer["state"] == "walking":
            fixer["path"] = []
            fixer["path_i"] = 0
            fixer["state"] = "idle"
            fixer["activity"] = "回到自己的活计"
            _add_memory(fixer, "kept_job", "阿禾说不用来了，我完成了原本的工作。", "修理铺", "阿禾", 0.6, true, float(state["time"]))
            var home: int = int(fixer["home_node"])
            _send(fixer, home, "回到自己的活计")
    state["flags"]["unique_light_photo"] = true
    state["flags"]["unique_photo_noted"] = true
    _note(state, "小满拍下了灯芯映出的独特光影。")
    queue_trigger("screening_start", SCREENING_TIME, "screening_start", {"late": false})


func _next_day() -> void:
    var host := person("host")
    var fixer := person("fixer")
    var shooter := person("shooter")
    if str(state["flags"]["screening"]) != "" and not bool(state["flags"]["lamp_core_delivered"]):
        # Row 1: 阿禾 remembers who lent the lamp.
        state["flags"]["prefer_fixer_for_repairs"] = true
        _add_memory(host, "next_day_thanks", "第二天优先找阿远维修，并当面道谢。", "修理铺", "阿远", 0.8, true, float(state["time"]))
        _add_memory(fixer, "next_day_thanked", "阿禾来道谢，还约了以后的维修。", "修理铺", "阿禾", 0.6, true, float(state["time"]))
        _note(state, "第二天：阿禾优先找阿远维修，并感谢他。")
    elif bool(state["flags"]["lamp_core_delivered"]):
        # Row 2: 小满 gives the player a photo.
        state["flags"]["photo_gift_ready"] = true
        _note(state, "第二天：小满送来一张可以挂在家里的照片。")
    elif bool(state["flags"]["exhibition"]):
        _note(state, "第二天：墙上挂着展览照片，两人谈起昨晚的合作，后续邀约变了。")
    _note(state, "新的一天开始了。")


# ---- player actions ---------------------------------------------------------
func switch_world(new_world: int) -> Dictionary:
    var px := float(state["player"]["x"])
    var py := float(state["player"]["y"])
    if data.walkable(px, py, new_world):
        state["world"] = new_world
        return {"ok": true, "moved": false, "pos": Vector2(px, py), "message": ""}
    var spot: Vector2 = data.nearest_walkable(px, py, new_world)
    if spot != Vector2.INF:
        state["world"] = new_world
        state["player"]["x"] = spot.x
        state["player"]["y"] = spot.y
        return {"ok": true, "moved": true, "pos": spot,
                "message": "脚下没有落脚处，挪到了最近的实地。"}
    # Nothing standable: return to the home door in the target world.
    var home := data.place_xy("home")
    state["world"] = new_world
    state["player"]["x"] = home.x
    state["player"]["y"] = home.y
    state["player"]["indoor"] = "home"
    return {"ok": true, "moved": true, "pos": home, "message": "这里过不去，回到了家门口。"}


func collect_afterglow(lamp_id: String) -> Dictionary:
    var key := "afterglow:" + lamp_id
    if bool(state["settled"].get(key, false)):
        return {"ok": false, "message": "这盏灯下的余光已经收过了。"}
    if int(state["world"]) != WorldData.WORLD_FANTASY:
        return {"ok": false, "message": "只有在奇幻世界里，路灯下才有游动的余光。"}
    state["settled"][key] = true
    state["inventory"]["afterglow"] = int(state["inventory"]["afterglow"]) + 1
    _note(state, "收走了一缕路灯下的余光。")
    return {"ok": true, "message": "收走一缕余光（共 %d 缕）。" % int(state["inventory"]["afterglow"])}


func take_lamp_core(source: String = "den") -> Dictionary:
    var key := "lamp_core:" + source
    if bool(state["settled"].get(key, false)):
        return {"ok": false, "message": "灯芯已经拿到了。"}
    state["settled"][key] = true
    state["inventory"]["lamp_core"] = int(state["inventory"].get("lamp_core", 0)) + 1
    _note(state, "从灯兽那里得到了灯芯。")
    return {"ok": true, "message": "得到一枚灯芯。"}


func claim_photo_gift() -> Dictionary:
    if not bool(state["flags"].get("photo_gift_ready", false)):
        return {"ok": false, "message": "现在还没有人送你照片。"}
    if bool(state["settled"].get("gift:photo", false)):
        return {"ok": false, "message": "照片已经给过你了。"}
    state["settled"]["gift:photo"] = true
    if not state["home"]["photos"].has("unique_light"):
        state["home"]["photos"].append("unique_light")
    _note(state, "小满送了你一张照片，可以挂在家里。")
    return {"ok": true, "message": "收下照片，可以挂在家里。"}


func hang_photo(photo: String) -> Dictionary:
    if not state["home"]["photos"].has(photo):
        return {"ok": false, "message": "你还没有这张照片。"}
    if bool(state["settled"].get("hang:" + photo, false)):
        return {"ok": false, "message": "已经挂好了。"}
    state["settled"]["hang:" + photo] = true
    state["flags"]["hung_" + photo] = true
    return {"ok": true, "message": "照片挂到了墙上。"}


## What a resident can say right now, limited to what they actually know.
func dialogue_for(npc_id: String) -> Array:
    var npc := person(npc_id)
    var lines: Array = []
    if knows(npc_id, "promise_broken"):
        lines.append("上次他答应了却没来，我这回不想再等。")
    if knows(npc_id, FACT_PLAYER_CORE):
        lines.append("多亏你送来灯芯，放映机才亮起来。")
    elif knows(npc_id, FACT_LAMP_FIXED) and npc_id == "host":
        lines.append("阿远借来了灯，今晚能照常放。")
    if knows(npc_id, FACT_LAMP_BROKEN) and not knows(npc_id, FACT_LAMP_FIXED):
        lines.append("灯坏了，正发愁呢。")
    if knows(npc_id, FACT_EXHIBITION) and npc_id == "shooter":
        lines.append("展板我来搬，照片展也能办得好看。")
    if knows(npc_id, FACT_SCREENING) and lines.is_empty():
        lines.append("今晚的放映真不错。")
    if lines.is_empty():
        lines.append("今天街上挺安静的。")
    return lines


## Dev-only inspection: why a resident chose what they chose.
func explain(npc_id: String) -> Dictionary:
    var npc := person(npc_id)
    var reasons: Array = []
    for entry in state["log"]:
        reasons.append("D%d %s  %s" % [int(entry["day"]), str(entry["stamp"]), str(entry["text"])])
    return {"name": npc.get("name", npc_id), "role": npc.get("role", ""),
            "personality": npc.get("personality", {}),
            "relations": npc.get("relations", {}),
            "memory": npc.get("memory", []),
            "state": npc.get("state", ""), "activity": npc.get("activity", ""),
            "flags": state["flags"], "timeline": reasons}


func narrative() -> Array:
    var out: Array = []
    for entry in state["log"]:
        out.append("D%d %s  %s" % [int(entry["day"]), str(entry["stamp"]), str(entry["text"])])
    return out


# ---- persistence ------------------------------------------------------------
func to_dict() -> Dictionary:
    return state.duplicate(true)


static func from_dict(saved: Dictionary, world_data: WorldData) -> RefCounted:
    var sim = load("res://scripts/world/world_sim.gd").new()
    sim.data = world_data
    sim.data_res = world_data
    sim.state = saved.duplicate(true)
    return sim
