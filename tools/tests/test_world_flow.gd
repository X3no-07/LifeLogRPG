extends SceneTree
## End-to-end check through the normal launcher entry: create a world from an
## installed map pack (synthetic fixture), wait for the worker, open the
## exploration scene, walk with real input, switch worlds, open the diary desk
## replay, save and reload.

const WorldData = preload("res://scripts/world/world_data.gd")
const REPLAY_JOB := "1799999999-1-abcdef01"

var failures: Array = []


func _initialize() -> void:
    call_deferred("_run")


func check(condition: bool, label: String) -> void:
    if not condition:
        failures.append(label)
        print("  FAIL ", label)


func make_replay() -> String:
    var dir := ProjectSettings.globalize_path("user://bakes").path_join(REPLAY_JOB)
    DirAccess.make_dir_recursive_absolute(dir.path_join("output"))
    var iso := {"city": "青水镇", "duration": 10.0, "meters": 120.0, "w": 1440, "h": 880,
        "art_source": "tinyworlds-downloaded-original", "surface_profile": "regional-osm",
        "vertical_pixels_per_metre": 0.98, "overture_ocean": false,
        "points": [[200.0, 300.0, 0.0], [420.0, 340.0, 5.0], [640.0, 380.0, 10.0]],
        "stops": [["甲", 200.0, 300.0], ["乙", 640.0, 380.0]]}
    var file := FileAccess.open(dir.path_join("output/iso.json"), FileAccess.WRITE)
    file.store_string(JSON.stringify(iso))
    file.close()
    for name in ["iso-ground.png", "iso-front.png"]:
        var image := Image.create(1440, 880, false, Image.FORMAT_RGBA8)
        image.fill(Color("#5a6b5e"))
        image.save_png(dir.path_join("output").path_join(name))
    var result := FileAccess.open(dir.path_join("result.json"), FileAccess.WRITE)
    result.store_string(JSON.stringify({"ok": true, "log_path": dir.path_join("output/iso.json")}))
    result.close()
    return dir


func _run() -> void:
    var ui: Control = load("res://scenes/launcher.tscn").instantiate()
    root.add_child(ui)
    await process_frame
    await process_frame
    var target := -1
    for i in range(ui.city.item_count):
        if str(ui._city_value(i)) == "青水镇":
            target = i
            break
    check(target >= 0, "installed map pack is listed")
    if target < 0:
        _finish()
        return
    ui._switch_city(target)
    await process_frame
    ui._create_world("青水镇")
    var waited := 0.0
    while not is_instance_valid(ui._world_scene) and waited < 120.0:
        await process_frame
        waited += 1.0 / 60.0
    check(is_instance_valid(ui._world_scene), "exploration scene opened (%.1fs)" % waited)
    if not is_instance_valid(ui._world_scene):
        _finish()
        return
    var world: Node = ui._world_scene
    for i in range(6):
        await process_frame
    check(world.sim != null, "simulation alive")
    check(world.data != null and world.data.tiles.size() > 0, "district tiles loaded")
    var rendered := 0
    for tile in world.data.tiles:
        if tile.get("rendered", false):
            rendered += 1
    check(rendered == world.data.tiles.size(), "all tiles rendered (%d/%d)" % [rendered, world.data.tiles.size()])
    check(str(world.sim.state["player"].get("indoor", "")) == "home", "starts at home")

    # Leave home through the real indoor interaction at the door.
    world._indoor_pos = Vector2(5.0, 6.3)
    world._interact()
    check(str(world.sim.state["player"].get("indoor", "")) == "", "door leads outside")
    var home_xy: Vector2 = world.data.place_xy("home")
    check(world.data.walkable(home_xy.x, home_xy.y, 0), "home door is walkable")

    # Walk with real input actions: the player moves and never leaves walkable ground.
    var start_x := float(world.sim.state["player"]["x"])
    var start_y := float(world.sim.state["player"]["y"])
    Input.action_press("ui_right")
    for i in range(40):
        await process_frame
    Input.action_release("ui_right")
    var moved_x := float(world.sim.state["player"]["x"])
    check(absf(moved_x - start_x) > 0.2 or float(world.sim.state["player"]["y"]) != start_y, "input moves the player")
    check(world.data.walkable(float(world.sim.state["player"]["x"]), float(world.sim.state["player"]["y"]), 0),
          "player stays on walkable ground")

    # Walk to the junction and switch worlds 20 times: nothing is duplicated.
    var junction: Dictionary = world.data.place("junction")
    world.sim.state["player"]["x"] = float(junction["x"])
    world.sim.state["player"]["y"] = float(junction["y"])
    check(world.data.walkable(float(junction["x"]), float(junction["y"]), 0), "junction is walkable")
    var npc_count: int = world.sim.state["npcs"].size()
    var settled: int = world.sim.state["settled"].size()
    for i in range(20):
        world.sim.switch_world(1 - int(world.sim.state["world"]))
    check(int(world.sim.state["world"]) == 0, "20 switches return to reality")
    check(world.sim.state["npcs"].size() == npc_count, "no duplicated residents")
    check(world.sim.state["settled"].size() == settled, "no duplicated events")

    # The diary desk opens a saved replay and returning does not change progress.
    var replay_dir := make_replay()
    world.sim.advance(1030.0)
    var clock_before: String = str(world.sim.clock_text())
    world._open_diary()
    await process_frame
    check(bool(world._diary_open), "diary replay opened from the desk")
    var frozen_clock: String = str(world.sim.clock_text())
    for i in range(40):
        await process_frame
    check(str(world.sim.clock_text()) == frozen_clock, "replay does not advance game time")
    world._close_diary()
    await process_frame
    check(not bool(world._diary_open), "diary closed back to the home")
    check(str(world.sim.clock_text()) == frozen_clock and frozen_clock == clock_before, "returning keeps progress")
    DirAccess.remove_absolute(replay_dir.path_join("result.json"))
    DirAccess.remove_absolute(replay_dir.path_join("output/iso.json"))
    DirAccess.remove_absolute(replay_dir.path_join("output/iso-ground.png"))
    DirAccess.remove_absolute(replay_dir.path_join("output/iso-front.png"))
    DirAccess.remove_absolute(replay_dir.path_join("output"))
    DirAccess.remove_absolute(replay_dir)

    # Save then reload.
    world._save(false)
    var clock: String = str(world.sim.clock_text())
    world.sim.advance(60.0)
    world._load()
    check(str(world.sim.clock_text()) == clock, "save/load restores the clock")

    # The street holds a full simulated evening without the player.
    world.sim.advance(2200.0)
    var flags: Dictionary = world.sim.state["flags"]
    print("  evening outcome: screening=", flags["screening"], " exhibition=", flags["exhibition"],
          " prefer_fixer=", flags["prefer_fixer_for_repairs"], " photo_gift=", flags["photo_gift_ready"])
    check(str(flags["screening"]) != "" or bool(flags["exhibition"]), "evening resolves on its own")
    var explained: Dictionary = world.sim.explain("host")
    check(explained.has("timeline") and explained["timeline"].size() > 0, "dev inspector explains decisions")
    for line in world.sim.narrative():
        print("    ", line)
    world._save(false)
    _finish()


func _finish() -> void:
    if failures.is_empty():
        print("WORLD_FLOW_OK")
        quit(0)
    else:
        print("WORLD_FLOW_FAILED ", failures)
        quit(1)
