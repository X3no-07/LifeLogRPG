extends SceneTree
## Real-region pass through the normal launcher entry: for each installed real
## map pack, create the world (launcher worker), open the exploration scene,
## check playable invariants and (when a window is available) save a capture.

const CITIES := ["青岛中山路", "海大西海岸新校", "西安曲江", "青岛浮山湾", "靖远县城"]

var out_dir := ""
var failures: Array = []


func _initialize() -> void:
    call_deferred("_run")


func check(condition: bool, label: String) -> void:
    if not condition:
        failures.append(label)
        print("  FAIL ", label)


func wait_frames(count: int) -> void:
    for i in range(count):
        await process_frame


func _run() -> void:
    out_dir = ProjectSettings.globalize_path("res://.local/shots")
    DirAccess.make_dir_recursive_absolute(out_dir)
    var ui: Control = load("res://scenes/launcher.tscn").instantiate()
    root.add_child(ui)
    await wait_frames(2)
    for city in CITIES:
        var target := -1
        for i in range(ui.city.item_count):
            if str(ui._city_value(i)) == city:
                target = i
                break
        if target < 0:
            print("[MISS] %s not listed" % city)
            failures.append(city + " not listed")
            continue
        ui._switch_city(target)
        await process_frame
        ui._create_world(city)
        var waited := 0.0
        while not is_instance_valid(ui._world_scene) and waited < 150.0:
            await process_frame
            waited += 1.0 / 60.0
        if not is_instance_valid(ui._world_scene):
            var status := str(ui.status.text) if ui.get("status") != null else "?"
            print("[FAIL] %s did not open after %.0fs: %s" % [city, waited, status])
            failures.append(city + " did not open")
            continue
        var world: Node = ui._world_scene
        await wait_frames(6)
        var stats: Dictionary = world.district.get("stats", {})
        var rendered := 0
        for tile in world.data.tiles:
            if tile.get("rendered", false):
                rendered += 1
        var places: Array = []
        for id in ["home", "junction", "plaza", "shop", "photo"]:
            var place: Dictionary = world.data.place(id)
            places.append("%s:%s" % [id, "ok" if not place.is_empty() and bool(place.get("reachable_from_home", false)) else "BAD"])
        check(rendered == world.data.tiles.size(), city + " all tiles rendered")
        check(str(world.sim.state["player"].get("indoor", "")) == "home", city + " starts at home")
        world.sim.state["player"]["indoor"] = ""
        var junction: Dictionary = world.data.place("junction")
        world.sim.state["player"]["x"] = float(junction["x"])
        world.sim.state["player"]["y"] = float(junction["y"])
        check(world.data.walkable(float(junction["x"]), float(junction["y"]), 0), city + " junction walkable")
        world._cam = world.data.project(float(junction["x"]), float(junction["y"]))
        world.sim.advance(1024.0)
        await wait_frames(24)
        if DisplayServer.get_name() != "headless":
            await RenderingServer.frame_post_draw
            var image := root.get_texture().get_image()
            image.save_png(out_dir.path_join("real_%s.png" % city))
        var fantasy_ok: bool = world.data.walkable(world.district["fantasy"]["bridges"][0]["points"][0][0],
            world.district["fantasy"]["bridges"][0]["points"][0][1], 1) if not world.district.get("fantasy", {}).get("bridges", []).is_empty() else false
        check(fantasy_ok, city + " fantasy crossing exists")
        print("[OK] %s  build=%.1fs  nodes=%d edges=%d buildings=%d named=%d tiles=%d  %s" % [
            city, waited, int(stats.get("nodes", 0)), int(stats.get("edges", 0)),
            int(stats.get("buildings", 0)), int(stats.get("named", 0)), rendered, " ".join(places)])
        ui._close_world()
        await wait_frames(3)
    if failures.is_empty():
        print("WORLD_REAL_OK")
        quit(0)
    else:
        print("WORLD_REAL_FAILED ", failures)
        quit(1)
