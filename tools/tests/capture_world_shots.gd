extends SceneTree
## Opens the real launcher, continues the installed world, and saves a few
## viewport captures for visual review. Dev-only helper; output stays local.

var out_dir := ""


func _initialize() -> void:
    call_deferred("_run")


func shot(name: String) -> void:
    await RenderingServer.frame_post_draw
    var image := root.get_texture().get_image()
    var path := out_dir.path_join(name)
    image.save_png(path)
    print("SHOT ", path)


func _run() -> void:
    out_dir = ProjectSettings.globalize_path("res://.local/shots")
    DirAccess.make_dir_recursive_absolute(out_dir)
    var ui: Control = load("res://scenes/launcher.tscn").instantiate()
    root.add_child(ui)
    await process_frame
    await process_frame
    await shot("launcher.png")
    ui._continue_world("青水镇")
    var waited := 0.0
    while not is_instance_valid(ui._world_scene) and waited < 30.0:
        await process_frame
        waited += 1.0 / 60.0
    if not is_instance_valid(ui._world_scene):
        print("NO_WORLD ", ui.status.text)
        quit(1)
        return
    var world: Node = ui._world_scene
    world.sim.state["player"]["indoor"] = "home"
    for i in range(12):
        await process_frame
    await shot("world_home_room.png")
    # Step outside to the junction, just after the lamp breaks.
    world.sim.state["player"]["indoor"] = ""
    var junction: Dictionary = world.data.place("junction")
    world.sim.state["player"]["x"] = float(junction["x"])
    world.sim.state["player"]["y"] = float(junction["y"])
    world.sim.advance(1023.0)
    world._cam = world.data.project(float(junction["x"]), float(junction["y"]))
    for i in range(30):
        await process_frame
    await shot("world_real_junction.png")
    world._switch_world()
    for i in range(30):
        await process_frame
    await shot("world_fantasy_junction.png")
    # Find the lamp beast's corner (fantasy-only) and capture it.
    var dens: Array = world.district.get("fantasy", {}).get("dens", [])
    if not dens.is_empty():
        var den: Dictionary = dens[0]
        world.sim.state["player"]["x"] = float(den["x"]) - 6.0
        world.sim.state["player"]["y"] = float(den["y"])
        world._cam = world.data.project(float(den["x"]), float(den["y"]))
        for i in range(30):
            await process_frame
        await shot("world_fantasy_den.png")
    # The plaza at screening time, in reality.
    world._switch_world()
    var plaza: Dictionary = world.data.place("plaza")
    world.sim.state["player"]["x"] = float(plaza["x"])
    world.sim.state["player"]["y"] = float(plaza["y"])
    world.sim.advance(1141.0)
    world._cam = world.data.project(float(plaza["x"]), float(plaza["y"]))
    for i in range(40):
        await process_frame
    await shot("world_real_plaza_19h.png")
    var story: Array = world.sim.narrative()
    print("STORY_LINES ", story.size())
    for line in story:
        print("  ", line)
    quit(0)
