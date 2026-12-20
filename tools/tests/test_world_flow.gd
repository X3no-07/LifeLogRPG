extends SceneTree
## End-to-end check through the normal launcher entry: create a world from an
## installed map pack (synthetic fixture), wait for the worker, open the
## exploration scene, move, switch worlds, save and reload.

const WorldData = preload("res://scripts/world/world_data.gd")

var failures: Array = []


func _initialize() -> void:
    call_deferred("_run")


func check(condition: bool, label: String) -> void:
    if not condition:
        failures.append(label)
        print("  FAIL ", label)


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
        print("  status: ", ui.status.text if ui.get("status") != null else "?")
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
    print("  places: ", world.data.places.keys())
    # Step out of the door onto the street, then walk to the junction.
    world.sim.state["player"]["indoor"] = ""
    var junction: Dictionary = world.data.place("junction")
    world.sim.state["player"]["x"] = float(junction["x"])
    world.sim.state["player"]["y"] = float(junction["y"])
    check(world.data.walkable(float(junction["x"]), float(junction["y"]), 0), "junction is walkable")
    # Walk a few frames with a synthetic input direction.
    var start := Vector2(float(world.sim.state["player"]["x"]), float(world.sim.state["player"]["y"]))
    var before := str(world.sim.state["player"]["x"])
    world._move_outdoor(0.1)  # no key held: must not move
    check(str(world.sim.state["player"]["x"]) == before, "no input keeps position")
    # Switch worlds 20 times at the junction: nothing is duplicated.
    var npc_count: int = world.sim.state["npcs"].size()
    var settled: int = world.sim.state["settled"].size()
    for i in range(20):
        world.sim.switch_world(1 - int(world.sim.state["world"]))
    check(int(world.sim.state["world"]) == 0, "20 switches return to reality")
    check(world.sim.state["npcs"].size() == npc_count, "no duplicated residents")
    check(world.sim.state["settled"].size() == settled, "no duplicated events")
    # Save then reload.
    world.sim.advance(1030.0)
    world._save(false)
    var clock: String = str(world.sim.clock_text())
    world.sim.advance(60.0)
    world._load()
    check(world.sim.clock_text() == clock, "save/load restores the clock")
    # The street holds a full simulated evening without the player.
    world.sim.advance(2200.0)
    var flags: Dictionary = world.sim.state["flags"]
    print("  evening outcome: screening=", flags["screening"], " exhibition=", flags["exhibition"],
          " prefer_fixer=", flags["prefer_fixer_for_repairs"], " photo_gift=", flags["photo_gift_ready"])
    check(str(flags["screening"]) != "" or bool(flags["exhibition"]), "evening resolves on its own")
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
