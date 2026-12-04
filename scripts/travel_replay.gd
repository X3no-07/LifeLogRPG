extends Node2D
signal return_requested
const JournalEventHud = preload("res://scripts/journal_event_hud.gd")
const Pixels = preload("res://scripts/pixel_transport.gd")
const MAP = preload("res://scenes/diary_replay.tscn")
const TransitLoading := preload("res://scripts/transit_loading.gd")
const CLOCK = preload("res://scripts/playback.gd")
const MODES := {"walking":"步行","bicycling":"骑车","driving":"开车","bus":"公交","subway":"地铁","train":"火车"}
var _event_hud: CanvasLayer
var _events: Array=[]
var _loading: CanvasLayer
var _controls_layer: CanvasLayer
var replay_path: String
var duration: float
var legs: Array
var font: SystemFont
var clock: Node
var stage := -1
var map_replay: Node
var slider: HSlider
var pause_button: Button
var speed_button: Button
var camera_button: Button
var local_camera := false
var label: Label

func _ready() -> void:
    texture_filter=CanvasItem.TEXTURE_FILTER_NEAREST
    var payload: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(replay_path))
    legs=payload["legs"]
    _events=payload.get("events",[])
    duration=float(payload["duration"])
    font=SystemFont.new()
    font.font_names=PackedStringArray(["Microsoft YaHei UI","Noto Sans CJK SC","Noto Sans CJK JP","Segoe UI"])
    clock=CLOCK.new()
    add_child(clock)
    clock.setup(duration,0.25,8.0,1.0)
    _controls()
    _event_hud=JournalEventHud.new()
    add_child(_event_hud)
    _loading=TransitLoading.new()
    add_child(_loading)
    clock.start()
    _present()

func _process(dt:float) -> void:
    clock.update(dt)
    _present()

func _present() -> void:
    var now:float=clock.current_time
    var i:=0
    while i+1<legs.size() and now>=float(legs[i]["t1"]): i+=1
    var leg:Dictionary=legs[i]
    if stage!=i:
        stage=i
        if is_instance_valid(map_replay):
            remove_child(map_replay)
            map_replay.queue_free()
            map_replay=null
        if leg["kind"]=="map":
            map_replay=MAP.instantiate()
            map_replay.replay_path=replay_path.get_base_dir().path_join(leg["scene"])
            map_replay.external_clock=true
            map_replay.travel_mode=str(leg["mode"])
            var stage_label:=str(leg.get("connection",""))
            if stage_label in ["推行接驳","步行接驳"]: stage_label="步行"
            if stage_label.is_empty():
                stage_label="到站停留" if leg.get("hold",false) else "路线回放"
            map_replay.stage_caption="%d/%d · %s" % [i+1,legs.size(),stage_label]
            map_replay.local_camera=local_camera
            add_child(map_replay)
    if is_instance_valid(map_replay):
        map_replay.travel_tick(clampf(now-float(leg["t0"]),0,float(leg["t1"])-float(leg["t0"])),clock.is_playing)
    var loading := _uses_loading(leg)
    if loading:
        _loading.show_frame(str(leg.get("visual_mode",leg.get("mode",""))),now-float(leg["t0"]))
    else:
        _loading.hide()
    _controls_layer.visible=not loading
    _sync_camera_button()
    _event_hud.update(_events,now)
    slider.set_value_no_signal(now)
    pause_button.text="暂停" if clock.is_playing else "播放"
    speed_button.text="×%.2f" % clock.play_speed
    label.text="%05.1f / %.1f 秒" % [now,duration]
    queue_redraw()

func _toggle_camera() -> void:
    if not is_instance_valid(map_replay): return
    local_camera=not local_camera
    map_replay.set_local_camera(local_camera)
    _sync_camera_button()

func _sync_camera_button() -> void:
    var available:=is_instance_valid(map_replay)
    camera_button.disabled=not available
    camera_button.set_pressed_no_signal(local_camera and available)
    camera_button.text=("镜头：局部" if local_camera else "镜头：全景") if available else "交通过场"
    camera_button.tooltip_text="点击或按 C，在全景和局部跟随之间切换" if available else "过场不显示地图；进入下一段地图后恢复所选镜头"

func _uses_loading(leg: Dictionary) -> bool:
    return (leg.get("kind")=="loading" and leg.get("mode")=="cross_region") or (
        leg.get("kind")=="transit" and leg.get("mode") in ["bus","subway"])

func _draw() -> void:
    if stage<0 or legs[stage]["kind"]!="transit" or _uses_loading(legs[stage]): return
    var l:Dictionary=legs[stage]
    var t:=clampf((float(clock.current_time)-float(l["t0"]))/(float(l["t1"])-float(l["t0"])),0,1)
    var text:String=MODES.get(l["mode"],"公共交通")
    var fade:=clampf(minf(t,1-t)*18.0,.0,1.0)
    draw_rect(Rect2(0,0,1280,782),Color("#0b151c"))
    draw_rect(Rect2(116,122,1048,504),Color("#13272d") * Color(fade*.65+.35,fade*.65+.35,fade*.65+.35))
    draw_string(font,Vector2(164,191),"LIFELOG RPG     ·     %d/%d" % [stage+1,legs.size()],HORIZONTAL_ALIGNMENT_LEFT,-1,19,Color("#a0c4bd"))
    draw_string(font,Vector2(164,260),text,HORIZONTAL_ALIGNMENT_LEFT,-1,43,Color("#f5e4b6"))
    var line_name:=TextLine.new()
    line_name.add_string(str(l.get("line","")),font,22)
    line_name.width=936
    line_name.text_overrun_behavior=TextServer.OVERRUN_TRIM_ELLIPSIS
    line_name.draw(get_canvas_item(),Vector2(164,289),Color("#b8cfcb"))
    draw_string(font,Vector2(164,346),"%s  →  %s" % [str(l["start"]).substr(0,18),str(l["end"]).substr(0,18)],HORIZONTAL_ALIGNMENT_LEFT,-1,31,Color.WHITE)
    for j in range(6):
        for k in range(4):
            var p:=Vector2(169+j*159,386+k*40)
            draw_rect(Rect2(p,Vector2(96,22)),Color("#1a3539"))
    if l["mode"]=="bus":
        draw_rect(Rect2(161,521,955,24),Color("#324346"))
        for j in range(15):
            draw_rect(Rect2(171+63*j,535,29,2),Color("#b09666"))
    else:
        for j in range(38):
            draw_rect(Rect2(163+25*j,521,5,24),Color("#5f5c55"))
        draw_line(Vector2(161,525),Vector2(1116,525),Color("#9aa6a3"),3)
        draw_line(Vector2(161,540),Vector2(1116,540),Color("#6d827f"),3)
    var cx:=lerpf(275,1004,t)
    Pixels.paint(self,Pixels.TRANSIT.get(l["mode"],Pixels.TRANSIT["bus"]),Vector2(cx,537),2.0)
    draw_string(font,Vector2(164,588),"OSM 站序匹配 · 中间不绘制路线 · 不含班次或实时耗时",HORIZONTAL_ALIGNMENT_LEFT,-1,19,Color("#b8cdc6"))

func _controls() -> void:
    var layer:=CanvasLayer.new()
    layer.layer=20
    _controls_layer=layer
    add_child(layer)
    var bar:=ColorRect.new()
    bar.position=Vector2(24,694); bar.size=Vector2(1232,73); bar.color=Color("#11242e")
    layer.add_child(bar)
    pause_button=_button(layer,"暂停",Vector2(44,708),Vector2(86,43),_toggle)
    _button(layer,"重播",Vector2(139,708),Vector2(78,43),func(): clock.reset(); _present())
    speed_button=_button(layer,"×1",Vector2(227,708),Vector2(78,43),func():
        clock.set_speed(.25 if clock.play_speed>=8 else clock.play_speed*2))
    _button(layer,"返回路线",Vector2(1138,708),Vector2(118,43),func(): return_requested.emit())
    camera_button=_button(layer,"镜头：全景",Vector2(889,26),Vector2(139,41),_toggle_camera)
    camera_button.toggle_mode=true
    slider=HSlider.new()
    slider.position=Vector2(320,708); slider.size=Vector2(650,31)
    slider.max_value=duration; slider.step=.01
    slider.value_changed.connect(func(t:float): clock.seek_to(t); _present())
    layer.add_child(slider)
    var attr:=Label.new()
    attr.position=Vector2(320,738)
    attr.text="© OpenStreetMap contributors · 离线路网 · 地图来源见画面左上"
    attr.add_theme_font_override("font",font)
    attr.add_theme_font_size_override("font_size",13)
    layer.add_child(attr)
    label=Label.new()
    label.position=Vector2(988,713)
    label.add_theme_font_override("font",font)
    label.add_theme_font_size_override("font_size",17)
    layer.add_child(label)

func _button(layer:CanvasLayer,caption:String,p:Vector2,s:Vector2,action:Callable) -> Button:
    var button:=Button.new()
    button.text=caption; button.position=p; button.size=s
    button.add_theme_font_override("font",font)
    button.add_theme_font_size_override("font_size",17)
    button.pressed.connect(action)
    layer.add_child(button)
    return button

func _toggle() -> void:
    if clock.is_finished(): clock.reset()
    else: clock.toggle()

func _unhandled_key_input(event:InputEvent) -> void:
    if event is InputEventKey and event.pressed and not event.echo:
        match event.keycode:
            KEY_ESCAPE: return_requested.emit()
            KEY_SPACE: _toggle()
            KEY_R: clock.reset()
            KEY_C: _toggle_camera()
            KEY_RIGHT: clock.seek_to(clock.current_time+3)
            KEY_LEFT: clock.seek_to(clock.current_time-3)
            KEY_UP: clock.set_speed(clock.play_speed*2)
            KEY_DOWN: clock.set_speed(clock.play_speed*.5)
