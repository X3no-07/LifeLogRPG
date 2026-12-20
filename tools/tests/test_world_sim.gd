extends SceneTree
## Headless checks for the dual-world simulation: the three evenings, a
## personality control, bystander ignorance, switching idempotency, and
## save/load while a resident is still walking.

const WorldData = preload("res://scripts/world/world_data.gd")
const WorldSim = preload("res://scripts/world/world_sim.gd")
const MASK_WALK := 1
const MASK_WATER := 5
const MASK_FANTASY := 4

var failures: Array = []


func _initialize() -> void:
    call_deferred("_run")


func check(condition: bool, label: String) -> void:
    if not condition:
        failures.append(label)
        print("  FAIL ", label)


func make_data() -> RefCounted:
    var d = WorldData.new()
    d.geo = {"k": 0.8, "kz": 0.98, "lon0": 120.0, "lat0": 35.0, "betaDeg": 0.0}
    d.nodes = [
        {"id": "n0", "x": 0.0, "y": 0.0},      # home / lodging
        {"id": "n1", "x": 120.0, "y": 0.0},    # junction
        {"id": "n2", "x": 240.0, "y": 0.0},    # plaza (host work)
        {"id": "n3", "x": 360.0, "y": 0.0},    # shop (fixer home/work)
        {"id": "n4", "x": 480.0, "y": 0.0},    # photo (shooter)
        {"id": "n5", "x": 240.0, "y": 120.0},  # den
    ]
    d.node_index = {}
    for i in range(d.nodes.size()):
        d.node_index[d.nodes[i]["id"]] = i
        d.adj.append([])
        d.fantasy_adj.append([])
    for i in range(d.nodes.size() - 1):
        var m := 120.0
        d.adj[i].append([i + 1, m])
        d.adj[i + 1].append([i, m])
    d.adj[2].append([5, 120.0])
    d.adj[5].append([2, 120.0])
    d.places = {
        "home": {"id": "home", "name": "家", "node": "n0", "x": 0.0, "y": 0.0},
        "junction": {"id": "junction", "name": "路口", "node": "n1", "x": 120.0, "y": 0.0},
        "plaza": {"id": "plaza", "name": "放映点", "node": "n2", "x": 240.0, "y": 0.0},
        "shop": {"id": "shop", "name": "修理铺", "node": "n3", "x": 360.0, "y": 0.0},
        "photo": {"id": "photo", "name": "摄影角", "node": "n4", "x": 480.0, "y": 0.0},
        "lodging": {"id": "lodging", "name": "住处", "node": "n0", "x": 0.0, "y": 0.0},
        "den": {"id": "den", "name": "灯兽的街角", "node": "n5", "x": 240.0, "y": 120.0},
    }
    d.district = {"seed": 7, "npcs": [
        {"id": "host", "role": "host", "name": "阿禾", "title": "店主", "home": "n0", "work": "n2",
         "personality": {"warmth": 0.7, "keep_promises": 0.8, "patience": 0.55, "ambition": 0.5}},
        {"id": "fixer", "role": "fixer", "name": "阿远", "title": "修理师", "home": "n3", "work": "n3",
         "personality": {"warmth": 0.65, "keep_promises": 0.75, "patience": 0.6, "ambition": 0.4}},
        {"id": "shooter", "role": "shooter", "name": "小满", "title": "摄影爱好者", "home": "n4", "work": "n4",
         "personality": {"warmth": 0.8, "keep_promises": 0.6, "patience": 0.75, "ambition": 0.7}},
        {"id": "bystander", "role": "bystander", "name": "阿岚", "title": "路人", "home": "n0", "work": "n1",
         "personality": {"warmth": 0.4, "keep_promises": 0.5, "patience": 0.5, "ambition": 0.3}},
    ]}
    # Walkable everywhere except a pond at x 60..90, y 60..90 (cells of 2 m,
    # origin (-200, 200)): reality water, fantasy float-bridge strip.
    var image := Image.create(200, 200, false, Image.FORMAT_L8)
    image.fill(Color(MASK_WALK / 255.0, MASK_WALK / 255.0, MASK_WALK / 255.0, 1.0))
    var origin_x := -200.0
    var origin_y := 200.0
    for row in range(200):
        for col in range(200):
            var x := origin_x + (col + 0.5) * 2.0
            var y := origin_y - (row + 0.5) * 2.0
            if x >= 60.0 and x <= 96.0 and y >= 60.0 and y <= 96.0:
                image.set_pixel(col, row, Color(MASK_WATER / 255.0, MASK_WATER / 255.0, MASK_WATER / 255.0, 1.0))
            if x >= 74.0 and x <= 80.0 and y >= 60.0 and y <= 96.0:
                image.set_pixel(col, row, Color(MASK_FANTASY / 255.0, MASK_FANTASY / 255.0, MASK_FANTASY / 255.0, 1.0))
    d.mask_image = image
    d.mask_meta = {"cell_m": 2.0, "cols": 200, "rows": 200, "origin_x": origin_x, "origin_y": origin_y}
    return d


func new_sim(options: Dictionary = {}) -> RefCounted:
    var data = make_data()
    return WorldSim.create(data.district, data, options)


func _run() -> void:
    print("== three evenings ==")
    # Row 1: the player never intervenes; the street still cooperates.
    var row1 = new_sim({})
    row1.advance(2200.0)
    check(str(row1.state["flags"]["screening"]) == "on_time", "row1 screening on time")
    check(not bool(row1.state["flags"]["exhibition"]), "row1 no exhibition")
    check(row1.knows("host", "lamp_fixed"), "row1 host remembers who lent the lamp")
    check(bool(row1.state["flags"]["prefer_fixer_for_repairs"]), "row1 next day prefers the fixer")
    check(row1.knows("fixer", "lamp_fixed"), "row1 fixer remembers lending")
    check(row1.person("fixer")["pos"][0] == 240.0, "row1 fixer walked to the plaza")
    print("  row1 log:")
    for line in row1.narrative():
        print("    ", line)

    # Row 2: same seed and street, but the player brings the lamp core at 17:00.
    var row2 = new_sim({})
    row2.advance(1020.0)
    row2.state["inventory"]["lamp_core"] = 1
    var delivered = row2.deliver_lamp_core()
    check(bool(delivered["ok"]), "row2 lamp core accepted")
    check(int(row2.state["inventory"]["lamp_core"]) == 0, "row2 core consumed once")
    row2.advance(2200.0)
    check(str(row2.state["flags"]["screening"]) == "on_time", "row2 screening on time")
    check(bool(row2.state["flags"]["fixer_cancelled"]), "row2 fixer's trip cancelled")
    check(bool(row2.state["flags"]["unique_light_photo"]), "row2 unique light photographed")
    check(bool(row2.state["flags"]["photo_gift_ready"]), "row2 photo gift next day")
    check(not row2.knows("fixer", "lamp_fixed"), "row2 fixer never lent the lamp")
    check(bool(row2.state["flags"]["photo_gift_ready"]), "row2 gift ready")
    var gift = row2.claim_photo_gift()
    check(bool(gift["ok"]), "row2 claim photo gift")
    check(row2.state["home"]["photos"].has("unique_light"), "row2 photo in home")
    var again = row2.claim_photo_gift()
    check(not bool(again["ok"]), "row2 gift cannot be claimed twice")
    var hang = row2.hang_photo("unique_light")
    check(bool(hang["ok"]), "row2 hang photo")
    check(not bool(row2.hang_photo("unique_light")["ok"]), "row2 hang once")
    print("  row2 log:")
    for line in row2.narrative():
        print("    ", line)

    # Row 3: a prior broken promise, no player help.
    var row3 = new_sim({"initial": {"promise_broken": true}})
    row3.advance(2200.0)
    check(bool(row3.state["flags"]["exhibition"]), "row3 exhibition instead")
    check(str(row3.state["flags"]["screening"]) == "", "row3 no screening")
    check(bool(row3.state["flags"]["wall_exhibition_photo"]), "row3 wall photo next day")
    check(row3.knows("shooter", "brought_boards"), "row3 shooter brought boards")
    check(row3.knows("host", "exhibition_night"), "row3 host remembers cooperation")
    check(str(row3.state["flags"]["future_invite"]) == "photo_exhibition", "row3 later invitation changes")
    check(not bool(row3.state["flags"]["fixer_called"]), "row3 fixer never called")
    print("  row3 log:")
    for line in row3.narrative():
        print("    ", line)

    print("== personality control ==")
    var warm = new_sim({"initial": {"personality": {"fixer": {"warmth": 0.65}}}})
    warm.advance(2200.0)
    var cold = new_sim({"initial": {"personality": {"fixer": {"warmth": 0.2}}}})
    cold.advance(2200.0)
    check(str(warm.state["flags"]["screening"]) == "on_time", "warm fixer arrives on time")
    check(str(cold.state["flags"]["screening"]) == "late", "cold fixer arrives late")
    check(str(cold.state["flags"]["fixer_plan"]) == "late", "cold fixer finishes old job first")
    print("  warm:", warm.state["flags"]["screening"], " cold:", cold.state["flags"]["screening"])

    print("== bystander ignorance ==")
    var row1b = new_sim({})
    row1b.advance(2200.0)
    check(not row1b.knows("bystander", "lamp_broken"), "bystander never heard the lamp broke")
    check(not row1b.knows("bystander", "lamp_fixed"), "bystander never heard who lent the lamp")
    check(not row1b.knows("bystander", "screening"), "bystander did not witness the screening")
    check(row1b.knows("host", "lamp_broken"), "host witnessed the lamp breaking")
    var lines: Array = row1b.dialogue_for("bystander")
    check(lines.size() == 1 and str(lines[0]).contains("安静"), "bystander dialogue has no secret")
    check(row1b.dialogue_for("host").size() > 0, "host dialogue present")

    print("== switching idempotency ==")
    var sim = new_sim({})
    sim.advance(1000.0)
    sim.state["inventory"]["lamp_core"] = 1
    sim.state["flags"]["lamp_core_delivered"] = true
    var settled_before: int = sim.state["settled"].size()
    var inventory_before: int = int(sim.state["inventory"]["lamp_core"])
    for i in range(20):
        var res = sim.switch_world(1 - int(sim.state["world"]))
        check(bool(res["ok"]), "switch %d ok" % i)
    check(int(sim.state["world"]) == 0, "20 switches return to reality")
    check(sim.state["settled"].size() == settled_before, "switching settles no events")
    check(int(sim.state["inventory"]["lamp_core"]) == inventory_before, "switching duplicates nothing")
    check(sim.state["npcs"].size() == 4, "switching duplicates no residents")
    # Switching onto water relocates to the nearest standable cell.
    sim.state["player"]["x"] = 80.0
    sim.state["player"]["y"] = 80.0
    sim.state["world"] = 1
    var back = sim.switch_world(0)
    check(bool(back["ok"]) and bool(back["moved"]), "reality landing relocates off the pond")
    var p: Vector2 = back["pos"]
    check(not (p.x > 60.0 and p.x < 96.0 and p.y > 60.0 and p.y < 96.0), "landed on dry land")
    # Fantasy can stand on the float bridge strip where reality is water.
    sim.state["player"]["x"] = 77.0
    sim.state["player"]["y"] = 80.0
    sim.state["world"] = 0
    var to_fantasy = sim.switch_world(1)
    if not (bool(to_fantasy["ok"]) and not bool(to_fantasy["moved"])):
        print("    debug code_at(77,80)=", sim.data.code_at(77.0, 80.0), " walkable=", sim.data.walkable(77.0, 80.0, 1), " res=", to_fantasy)
    check(bool(to_fantasy["ok"]) and not bool(to_fantasy["moved"]), "fantasy keeps position on bridge")
    var glow1 = sim.collect_afterglow("lamp0")
    var glow2 = sim.collect_afterglow("lamp0")
    check(bool(glow1["ok"]) and not bool(glow2["ok"]), "afterglow collected once")
    check(int(sim.state["inventory"]["afterglow"]) == 1, "one afterglow only")

    print("== save and load ==")
    # While the fixer is still walking to the plaza.
    var a = new_sim({})
    a.advance(1010.0)
    var mid = a.to_dict()
    var b = WorldSim.from_dict(mid, a.data)
    a.advance(2200.0)
    b.advance(2200.0)
    check(a.narrative() == b.narrative(), "resume mid-walk matches uninterrupted run")
    check(str(b.state["flags"]["screening"]) == "on_time", "resumed run still screens")
    # After the lamp core was delivered.
    var c = new_sim({})
    c.advance(1020.0)
    c.state["inventory"]["lamp_core"] = 1
    c.deliver_lamp_core()
    var after_core = c.to_dict()
    var d = WorldSim.from_dict(after_core, c.data)
    c.advance(2200.0)
    d.advance(2200.0)
    check(c.narrative() == d.narrative(), "resume after core delivery matches")
    check(bool(d.state["flags"]["fixer_cancelled"]), "cancellation survives save/load")
    check(bool(d.state["flags"]["photo_gift_ready"]), "next-day gift survives save/load")
    check(not bool(d.deliver_lamp_core()["ok"]), "core cannot be delivered twice after load")

    print("== determinism ==")
    var x1 = new_sim({"seed": 7})
    var x2 = new_sim({"seed": 7})
    x1.advance(2200.0)
    x2.advance(2200.0)
    check(x1.narrative() == x2.narrative(), "same seed same story")

    if failures.is_empty():
        print("WORLD_SIM_OK")
        quit(0)
    else:
        print("WORLD_SIM_FAILED ", failures.size(), " ", failures)
        quit(1)
