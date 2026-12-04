extends SceneTree

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var scene:=preload("res://scripts/transit_loading.gd").new()
    root.add_child(scene)
    scene.show_frame("bus",0.2)
    assert(scene._sprite.visible and scene._caption.text=="loading...")
    scene.show_frame("generic",0.2)
    assert(scene.visible and not scene._sprite.visible and scene._caption.text.begins_with("loading"))
    scene.show_frame("hsr",0.2)
    assert(scene._sprite.visible and scene._mode=="hsr")
    print("NEUTRAL_GENERIC_LOADING_OK")
    quit()
