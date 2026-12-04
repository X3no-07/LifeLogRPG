extends SceneTree
## Run only in an isolated app data directory with -- --fixture-delete-history.
const History=preload("res://scripts/replay_history.gd")
const A:="1730000000-10-12345678"
const B:="1730000000-20-23456789"
const PENDING:="1730000000-30-3456789a"
const BROKEN:="1730000000-40-456789ab"
var failures:=0
var checks:=0

func _initialize() -> void:
    call_deferred("run")

func write(path:String,value:Variant) -> void:
    var f:=FileAccess.open(path,FileAccess.WRITE)
    f.store_string(JSON.stringify(value))
    f.close()

func validate(ok:bool,message:String) -> void:
    checks+=1
    if not ok:
        failures+=1
        push_error(message)

func replay(id:String,log_path:String) -> void:
    var dir:="user://bakes".path_join(id)
    var out:=dir.path_join("output")
    DirAccess.make_dir_recursive_absolute(out)
    write(dir.path_join("result.json"),{"ok":true,"log_path":log_path})
    write(out.path_join("iso.json"),{"city":"测试区","duration":5,"meters":200,
        "points":[[30,30,0],[40,40,5]],"stops":[["起点",30,30],["终点",40,40]]})
    var img:=Image.create(800,489,false,Image.FORMAT_RGBA8)
    img.fill(Color("#46556a"))
    img.save_png(out.path_join("iso-ground.png"))
    img.fill(Color.TRANSPARENT)
    img.save_png(out.path_join("iso-front.png"))

func run() -> void:
    if "--fixture-delete-history" not in OS.get_cmdline_user_args() or DirAccess.dir_exists_absolute("user://bakes"):
        push_error("A fresh isolated application data folder is required.")
        quit(2)
        return
    replay(A,"/outside/app/iso.json")
    replay(B,"/outside/app/iso.json")
    var pending:="user://bakes".path_join(PENDING)
    DirAccess.make_dir_recursive_absolute(pending)
    write(pending.path_join("result.json"),{"ok":true,"stops":[]})
    var broken:="user://bakes".path_join(BROKEN)
    DirAccess.make_dir_recursive_absolute(broken)
    write(broken.path_join("result.json"),{"ok":true,"log_path":"iso.json"})
    DirAccess.make_dir_recursive_absolute("user://map-packs")
    write("user://map-packs/regions.json",{"regions":[{"city":"独立地图"}]})
    validate(History.scan()["entries"].size()==2,"two complete local replays are visible")
    validate(not History.remove("../"+A) and not History.remove(PENDING) and not History.remove(BROKEN),
        "refuse traversal, preview jobs, and broken records")
    var dir:=DirAccess.open("user://")
    DirAccess.make_dir_absolute("user://outside")
    write("user://outside/sentinel.json",{"protected":true})
    var link:=dir.create_link(ProjectSettings.globalize_path("user://outside"),"replay-trash")
    if link==OK:
        validate(not History.remove(A) and FileAccess.file_exists("user://outside/sentinel.json"),
            "symlink archive refused before any movement")
        dir.remove("replay-trash")
    validate(History.remove(A),"archive exactly one selected replay")
    validate(not DirAccess.dir_exists_absolute("user://bakes".path_join(A)) and
        History.inspect_in("user://replay-trash",A,true).has("path"),
        "archived replay remains readable but absent from live folder")
    validate(History.inspect(B,true).has("path") and History.scan()["entries"].size()==1,
        "other replay remains readable and listed")
    validate(FileAccess.file_exists("user://map-packs/regions.json") and DirAccess.dir_exists_absolute(pending),
        "independent maps and preview jobs untouched")
    replay(A,"/another/old/path/iso.json")
    validate(History.remove(A) and History.inspect_in("user://replay-trash",A,true).has("path") and
        DirAccess.get_directories_at("user://replay-trash").size()==2,
        "archive name collision retains both saves")
    validate(not History.remove(A),"previously archived replay will not remove anything again")
    print("DELETE HISTORY CHECKS: ",checks-failures,"/",checks)
    quit(1 if failures else 0)
