extends SceneTree

var received: Variant

func _initialize() -> void:
    var worker := preload("res://scripts/web_worker.gd").new()
    root.add_child(worker)
    worker.finished.connect(func(result:Variant): received=result)
    var id := "pack-12345678901234"
    var catalog := {"regions":[{"id":id,"city":"公开测试区","bbox":[108.9,34.2,109.0,34.3]}]}
    var encoded := Marshalls.raw_to_base64("sample-map".to_utf8_buffer())
    if not worker._save_catalog(catalog,{id + ".osm.gz":encoded}):
        push_error("Could not save a browser map")
        quit(1)
        return
    var maps:Dictionary=worker._client_maps()
    if maps.files.get(id+".osm.gz") != encoded or maps.entries.size()!=1:
        push_error("Map did not round-trip through the browser cache")
        quit(1)
        return
    var output_root := ProjectSettings.globalize_path("user://bakes/web-test")
    worker._job_dir=output_root
    var packet := {"catalog":catalog,"maps":{},"result":{"ok":true,"log_path":"iso.json"},
        "artifacts":{"iso.json":Marshalls.raw_to_base64("{}".to_utf8_buffer())}}
    worker._on_complete(HTTPRequest.RESULT_SUCCESS,200,PackedStringArray(),JSON.stringify(packet).to_utf8_buffer())
    if not received is Dictionary or not received.get("ok") or not FileAccess.file_exists(output_root.path_join("output/iso.json")):
        push_error("Web worker did not save or return the requested replay")
        quit(1)
        return
    if worker._save_catalog({"regions":[]},{}) != true or FileAccess.file_exists("user://map-packs/regions/"+id+".osm.gz"):
        push_error("Removed map remained registered")
        quit(1)
        return
    var trash:=DirAccess.open("user://map-trash")
    if trash==null or trash.get_directories().is_empty():
        push_error("Removed browser map was not archived")
        quit(1)
        return
    print("WEB_WORKER_CACHE_AND_OUTPUT_OK")
    worker.queue_free()
    quit(0)
