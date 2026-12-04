extends SceneTree
## Run with an empty XDG_DATA_HOME (or equivalent isolated application data dir):
## godot --headless --path . -s res://tools/tests/test_local_history.gd -- --isolated-history-fixture

const HISTORY=preload("res://scripts/replay_history.gd")
const LAUNCHER=preload("res://scenes/launcher.tscn")
const WALK:="1730000000-9-12345678"
const TRAVEL:="1730000000-100-23456789"
const MISSING:="1730000100-100-3456789a"
const ESCAPE:="1730000101-100-456789ab"
const PREVIEW:="1730000102-100-56789abc"
var checks:=0
var failed:=0

func _initialize() -> void:
    call_deferred("_test")

func _verify(ok:bool,note:String) -> void:
    checks+=1
    if not ok:
        failed+=1
        push_error(note)

func _write(path:String,data:Variant) -> void:
    var f:=FileAccess.open(path,FileAccess.WRITE)
    f.store_string(JSON.stringify(data))
    f.close()

func _iso(folder:String,duration:float,hold:bool=false,write_map:bool=true) -> void:
    DirAccess.make_dir_recursive_absolute(folder)
    var image:=Image.create(800,489,false,Image.FORMAT_RGBA8)
    image.fill(Color("#62867a"))
    image.save_png(folder.path_join("iso-ground.png"))
    image.fill(Color.TRANSPARENT)
    if write_map: image.save_png(folder.path_join("iso-front.png"))
    var end_x:=70 if hold else 180
    var data:={"duration":duration,"meters":0 if hold else 223,"city":"济宁",
        "points":[[70,120,0],[end_x,120,duration]],"stops":[["测试起点",70,120],["测试终点",end_x,120]]}
    if hold:
        data["stops"]=[["测试起点",70,120]]
        data["events"]=[{"kind":"stay","stop":"测试起点","t0":0.0,"t1":duration}]
    _write(folder.path_join("iso.json"),data)

func _success(job:String,name:String) -> void:
    _write("user://bakes".path_join(job).path_join("result.json"),
        {"ok":true,"log_path":"D:/an/old/installation".path_join(name)})

func _test() -> void:
    if "--reopen-history-fixture" in OS.get_cmdline_user_args():
        var reopen:=HISTORY.scan()
        var expected:=OS.get_cmdline_user_args().find("--reopen-history-fixture")
        var count:=int(OS.get_cmdline_user_args()[expected+1])
        _verify(reopen["entries"].size()==count,"Expected count of complete saves after restart")
        var existing:Control=LAUNCHER.instantiate()
        root.add_child(existing)
        await process_frame
        existing.history_button.pressed.emit()
        for i in range(existing.history_list.item_count):
            existing.history_list.select(i)
            existing.history_play.pressed.emit()
            _verify(is_instance_valid(existing._replay_scene) and existing._worker_pid==-1,"Saved replay reopens after app restart without worker")
            if is_instance_valid(existing._replay_scene):
                await process_frame
                existing._replay_scene.return_requested.emit()
                await process_frame
        print("HISTORY REOPEN: ",checks-failed,"/",checks)
        quit(1 if failed else 0)
        return
    if "--isolated-history-fixture" not in OS.get_cmdline_user_args() or DirAccess.dir_exists_absolute("user://bakes"):
        push_error("Require explicit fixture flag and isolated empty application data directory.")
        quit(2)
        return
    _iso("user://bakes".path_join(WALK).path_join("output"),8.0)
    _success(WALK,"iso.json")
    var folder:="user://bakes".path_join(TRAVEL).path_join("output")
    _iso(folder.path_join("1"),3.0,true)
    _iso(folder.path_join("2"),6.0)
    var legs:=[
        {"mode":"bus","kind":"transit","line":"1","start":"甲公交站","end":"乙公交站","t0":0.0,"t1":3.0},
        {"mode":"walking","kind":"map","hold":true,"start":"乙公交站","end":"乙公交站","t0":3.0,"t1":6.0,"scene":"1/iso.json"},
        {"mode":"walking","kind":"map","start":"乙公交站","end":"最后一站","t0":6.0,"t1":12.0,"scene":"2/iso.json"}
    ]
    _write(folder.path_join("travel.json"),{"kind":"travel","duration":12,"city":"济宁","legs":legs})
    _success(TRAVEL,"travel.json")
    _iso("user://bakes".path_join(MISSING).path_join("output"),8.0,false,false)
    _success(MISSING,"iso.json")
    var outside:="user://bakes".path_join(ESCAPE).path_join("output")
    DirAccess.make_dir_recursive_absolute(outside)
    var tampered:=legs.duplicate(true)
    tampered[1]["scene"]="../"+TRAVEL+"/output/1/iso.json"
    _write(outside.path_join("travel.json"),{"kind":"travel","duration":12,"city":"济宁","legs":tampered})
    _success(ESCAPE,"travel.json")
    DirAccess.make_dir_recursive_absolute("user://bakes".path_join(PREVIEW))
    _write("user://bakes".path_join(PREVIEW).path_join("result.json"),{"ok":true,"stops":[]})
    var listing:=HISTORY.scan()
    _verify(listing["entries"].size()==2,"Only complete replay jobs must appear")
    _verify(listing["damaged"]==2,"Incomplete and escaped replay jobs must count damaged")
    _verify(HISTORY.inspect("../"+WALK).is_empty(),"Job symbols cannot escape application data")
    _verify(HISTORY.inspect(TRAVEL,true).has("path"),"Mixed replay including a valid hold loads without worker")
    _verify(HISTORY.inspect(WALK,true).has("path"),"Pure walking replay loads without worker")
    var app:Control=LAUNCHER.instantiate()
    root.add_child(app)
    await process_frame
    app.history_button.pressed.emit()
    _verify(app.history_view.visible and app.history_list.item_count==2,"Real launcher opens the history view")
    if app.history_list.item_count==2:
        _verify(app.history_entries[0]["id"]==TRAVEL,"Subsecond ordering is newest first")
        app.history_play.pressed.emit()
        _verify(is_instance_valid(app._replay_scene) and app._worker_pid==-1,"History opens replay without starting the Python worker")
        if is_instance_valid(app._replay_scene): app._replay_scene.return_requested.emit()
        await process_frame
        _verify(app.history_view.visible,"Returning from replay restores history")
        app.history_list.select(1)
        app.history_play.pressed.emit()
        _verify(is_instance_valid(app._replay_scene) and app._worker_pid==-1,"Second saved replay also opens without worker")
        if is_instance_valid(app._replay_scene): app._replay_scene.return_requested.emit()
    if "--delete-history-fixture" in OS.get_cmdline_user_args():
        await process_frame
        var cache:="user://map-packs/regions"
        var test_file:=cache.path_join("pack-123456789abcde.osm.gz")
        DirAccess.make_dir_recursive_absolute(cache)
        var test_map:=FileAccess.open(test_file,FileAccess.WRITE)
        test_map.store_string("isolated placeholder, not a real downloaded map")
        test_map.close()
        _write("user://map-packs/regions.json",{"regions":[{"id":"pack-123456789abcde","city":"验收地图"}]})
        app._reset_region_options()
        app.city.select(app.city.item_count-1)
        app._sync_remove_map()
        _verify(app._delete_map_button.visible,"Downloaded map has a delete button")
        app._delete_map_button.pressed.emit()
        var map_dialog:Variant=app.get_children().back()
        _verify(map_dialog is ConfirmationDialog and "验收地图" in map_dialog.dialog_text,"Map delete requires confirmation")
        map_dialog.canceled.emit()
        await process_frame
        _verify(FileAccess.file_exists(test_file),"Cancel leaves the selected map unchanged")
        app.history_list.select(0)
        app.history_delete.pressed.emit()
        var replay_dialog:Variant=app.get_children().back()
        _verify(replay_dialog is ConfirmationDialog and "甲公交站" in replay_dialog.dialog_text,"Replay delete requires confirmation")
        replay_dialog.confirmed.emit()
        await process_frame
        _verify(HISTORY.inspect(TRAVEL).is_empty() and HISTORY.inspect(WALK,true).has("path"),"Only selected replay is removed")
        _verify(FileAccess.file_exists(test_file),"Removing a replay leaves maps unchanged")
        app._delete_map_button.pressed.emit()
        map_dialog=app.get_children().back()
        map_dialog.confirmed.emit()
        var attempts:=0
        while app.busy and attempts<150:
            await create_timer(0.06).timeout
            attempts+=1
        _verify(not FileAccess.file_exists(test_file) and HISTORY.inspect(WALK,true).has("path"),"Removing a map leaves replay intact")
    print("HISTORY CHECKS: ",checks-failed,"/",checks)
    quit(1 if failed else 0)
