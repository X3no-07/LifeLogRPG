extends SceneTree

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var ui:Control=load("res://scenes/launcher.tscn").instantiate()
    root.add_child(ui)
    await process_frame
    ui._local_origin={"name":"太平顶","kind":"node","osm":"1"}
    ui._local_end={"name":"五四广场","kind":"way","osm":"2"}
    ui._local_generated="从太平顶步行到五四广场。"
    ui.diary.text="从太平顶步行到五四广场。 吃了个馄饨"
    assert(ui._route_fragment()=="")
    assert(ui.preselected_local_route().size()==2)
    ui.diary.text="从太平顶步行到五四"
    assert(ui._route_fragment()=="五四")
    assert(ui.preselected_local_route().is_empty())
    print("DIARY_ROUTE_DRAFT_OK")
    quit()
