extends SceneTree
const Travel := preload("res://scripts/travel_replay.gd")
var failures := 0

func _initialize() -> void:
    call_deferred("run")

func check(condition: bool, description: String) -> void:
    print(("PASS " if condition else "FAIL ")+description)
    if not condition: failures+=1

func run() -> void:
    var dir:=OS.get_environment("LIFELOG_QA_CAPTURE")
    var modes:=["bus","subway","train","hsr","airplane"]
    for mode in modes:
        var path:="user://loading-qa.json"
        var f:=FileAccess.open(path,FileAccess.WRITE)
        f.store_string(JSON.stringify({"duration":6,"legs":[{"kind":"loading","mode":"cross_region","visual_mode":mode,"start":"出发","end":"到达","t0":0,"t1":1},{"kind":"transit","mode":"train","start":"甲","end":"乙","line":"回放恢复测试","t0":1,"t1":6}]}))
        f.close()
        var node:=Travel.new()
        node.replay_path=path
        root.add_child(node)
        node.set_process(false)
        node.clock.seek_to(.28)
        node._present()
        await RenderingServer.frame_post_draw
        var pic:=root.get_texture().get_image()
        var base:=pic.get_pixel(300,300)
        var blocked:bool=not node._controls_layer.visible and node._loading.visible
        var frame_x:float=node._loading._frame.region.position.x
        var has_art:=false
        for x in range(1090,1250):
            for y in range(604,724):
                if pic.get_pixel(x,y).v>.1: has_art=true
        check(base==Color.BLACK and blocked and frame_x==320 and has_art,"跨地区 "+mode+"：黑底、右下角原动画、控制栏隐藏")
        if not dir.is_empty(): pic.save_png(dir.path_join("04-loading-"+mode+".png"))
        node.clock.seek_to(1.01)
        node._present()
        check(not node._loading.visible and node._controls_layer.visible,"切出加载幕 "+mode)
        node.queue_free()
        await process_frame
    quit(failures)
