extends Node2D
signal return_requested
const Lobby = preload("res://scripts/wanda_lobby.gd")
const JournalEventHud = preload("res://scripts/journal_event_hud.gd")
const Pixels = preload("res://scripts/pixel_transport.gd")
const Walker = preload("res://scripts/player.gd")
const Timeline = preload("res://scripts/playback.gd")
const CAP = Color("#101b26")
const GOLD = Color("#ffe294")
const ICE = Color("#b4fffb")
var _texture_scale := Vector2.ONE
const VIEW = Rect2(0, 0, 1280, 782)
const FOLLOW_ZOOM := 2.5
const WALK_BUILD_TILE := 30
const WALK_FRAME_PX := 45.0
const WALK_HEIGHT_M := 1.72
const MIN_WALK_FRAME_PX := 10.0
const MAX_WALK_FRAME_PX := 14.0
var _actor_world_scale := 1.0
var _lobby_start:=-1.0
var _lobby_end:=-1.0
var _room_alpha:=0.0
var _room_push:=0.0
var _room_in:=0.0
var _room_turn:=0
var _room_moving:=false
var _room_out:=false
var _event_hud: CanvasLayer
var _events: Array=[]
var replay_path: String
var external_clock := false
var travel_mode := "walking"
var stage_caption := ""
var travel_playing := false
var _travel_heading := Vector2.RIGHT
var _scene_time := 0.0
var _npc_name := ""
var duration: float
var city_name: String
var building_release: String
var art_source: String
var height_layer: String
var height_summary := ""
var showcase_style := false
var surface_profile := ""
var has_terrain := false
var overture_ocean := false
var meters: int
var back_button: Button
var points: Array = []
var named_stops: Array = []
var screen_points := PackedVector2Array()
var base: ImageTexture
var foreground: ImageTexture
var mask: Image
var playback: Node
var player: Node2D
var prev := Vector2.ZERO
var foot := Vector2.ZERO
var cached_index: int = 0
var covered := false
var elapsed := 0.0
var obscured_frames := 0
var total_frames := 0
var overs: Array[Vector2] = []
var font: SystemFont
var canvas: CanvasLayer
var slider: HSlider
var pause_button: Button
var speed_button: Button
var camera_button: Button
var local_camera := false
var _map_view_scale := 1.0
var _map_view_offset := Vector2.ZERO


func _ready() -> void:
    texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
    font = SystemFont.new()
    font.font_names = PackedStringArray(["Microsoft YaHei UI", "Noto Sans CJK SC","Noto Sans CJK JP","Segoe UI","DejaVu Sans"])
    playback = Timeline.new()
    add_child(playback)
    player = Walker.new()
    add_child(player)
    player.build(WALK_BUILD_TILE)
    player.z_index = 10
    if not external_clock:
        _controls()
        _event_hud=JournalEventHud.new()
        add_child(_event_hud)
    _load_route()

func _read_image(s: String) -> Image:
    if ResourceLoader.exists(s, "Texture2D"):
        var tex := load(s) as Texture2D
        if tex:
            return tex.get_image()
    var im := Image.new()
    var result := im.load_png_from_buffer(FileAccess.get_file_as_bytes(s))
    assert(result == OK, s)
    return im

func _load_route() -> void:
    var folder:=replay_path.get_base_dir()
    var payload: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(replay_path))
    duration=float(payload["duration"])
    city_name=payload["city"]
    building_release=str(payload.get("building_release",""))
    art_source=str(payload.get("art_source",""))
    height_layer=str(payload.get("height_layer",""))
    var height_counts:Variant=payload.get("height_counts")
    if height_counts is Dictionary:
        var tagged:=int(height_counts.get("osm_height",0))+int(height_counts.get("osm_levels",0))
        var missing:=int(height_counts.get("illustrative",0))+int(height_counts.get("default",0))
        height_summary="高度/层数标注 %d · 缺失 %d（示意）" % [tagged,missing]
    surface_profile=str(payload.get("surface_profile",""))
    has_terrain=payload.get("terrain") is Dictionary
    overture_ocean=bool(payload.get("overture_ocean",false))
    showcase_style=surface_profile in ["jining-showcase","regional-esa","regional-osm"]
    meters=int(payload["meters"])
    mask = _read_image(folder.path_join("iso-front.png"))
    foreground = ImageTexture.create_from_image(mask)
    base = ImageTexture.create_from_image(_read_image(folder.path_join("iso-ground.png")))
    _texture_scale = VIEW.size / Vector2(base.get_size())
    _actor_world_scale = actor_world_scale(payload, _texture_scale.y)
    points = payload["points"]
    named_stops = payload["stops"].duplicate(true)
    # Display old saved checkpoints with the concise labels too, without editing saves.
    for stop in named_stops:
        var label:=str(stop[0])
        for suffix in ["（推行接驳）","（步行接驳）"]:
            var clean:=label.trim_suffix(suffix)
            if clean in ["骑行起点","骑行终点","上车点","下车点"]:
                stop[0]=clean
                break
    _events=payload.get("events",[])
    for event in _events:
        if event.get("room")=="wanda_lobby":
            if _lobby_start<0:_lobby_start=float(event["t0"])
            _lobby_end=float(event["t1"])
    for x in points:
        screen_points.append(Vector2(x[0], x[1]) * _texture_scale)
    _sample_hidden_dashes()
    playback.setup(duration, 0.25, 8.0, 1.0)
    playback.start()
    if not external_clock:
        slider.max_value=duration
        slider.set_value_no_signal(0.0)
    foot = screen_points[0]
    prev = foot
    _position_at(0.0)

func _masked(p: Vector2) -> bool:
    var g := Vector2i((p / _texture_scale).floor())
    if g.x < 0 or g.y < 0 or g.x >= mask.get_width() or g.y >= mask.get_height():
        return false
    return mask.get_pixelv(g).a > 0.4

func _sample_hidden_dashes() -> void:
    overs.clear()
    for i in range(1, screen_points.size()):
        var a := screen_points[i-1]
        var b := screen_points[i]
        var dist := a.distance_to(b)
        if dist < 1.0:
            continue
        for n in range(0, int(dist), 9):
            var pos := a.lerp(b, n / dist)
            if _masked(pos):
                overs.append(pos)

func _position_at(t: float) -> void:
    while cached_index + 1 < points.size()-1 and t > float(points[cached_index+1][2]):
        cached_index += 1
    while cached_index > 0 and t < float(points[cached_index][2]):
        cached_index -= 1
    var a: Array = points[cached_index]
    var b: Array = points[cached_index+1]
    var f := clampf((t - float(a[2])) / maxf(0.0001, float(b[2])-float(a[2])), 0.0, 1.0)
    foot = screen_points[cached_index].lerp(screen_points[cached_index+1], f)
    var heading := screen_points[cached_index+1] - screen_points[cached_index]
    _scene_time=t
    _travel_heading=heading
    _npc_name=""
    for event in _events:
        if event.get("kind")=="speech" and t>=float(event["t0"]) and t<float(event["t1"]):
            _npc_name=str(event.get("speaker",""))
            break
    _update_lobby(t)
    _sync_camera()
    player.visible = travel_mode=="walking"
    var moving:bool=travel_playing if external_clock else playback.is_playing
    if _room_alpha>.48:
        heading=Lobby.project(Lobby.LINGER,_room_turn)-Lobby.project(Lobby.ENTRY,_room_turn)
        if _room_out: heading=-heading
    player.set_walk_state(heading,moving and (_room_moving if _room_alpha>.48 else heading.length_squared()>.2))
    covered = _masked(foot) and _room_alpha<.48
    player.modulate = Color(0.33, 1.0, 0.95, 0.63) if covered else Color.WHITE

# World-space calculations (including occlusion) never depend on the camera.
# Pixel-align the translation, and clamp to the image bounds at either edge.
static func follow_offset(target: Vector2) -> Vector2:
    var extent := VIEW.size * FOLLOW_ZOOM
    return (VIEW.size * .5 - target * FOLLOW_ZOOM).clamp(VIEW.size - extent, Vector2.ZERO).round()

func set_local_camera(enabled: bool) -> void:
    local_camera=enabled
    if is_instance_valid(camera_button):
        camera_button.text="镜头：局部" if enabled else "镜头：全景"
        camera_button.button_pressed=enabled
    _sync_camera()
    queue_redraw()

func replay_screen_position() -> Vector2:
    return (foot * _map_view_scale + _map_view_offset).round()

func _update_lobby(t:float) -> void:
    _room_alpha=0
    _room_push=0
    _room_in=0
    _room_moving=false
    _room_out=false
    if travel_mode!="walking" or _lobby_start<0 or t<_lobby_start-.7 or t>=_lobby_end+.62: return
    var a:=_lobby_start
    var b:=_lobby_end
    _room_push=smoothstep(a-.7,a+.12,t)*(1.0-smoothstep(b-.08,b+.62,t))
    if t<a or t>=b:return
    var fade:=minf(.66,(b-a)*.22)
    var walk_len:=minf(1.44,(b-a)*.31)
    _room_alpha=smoothstep(a,a+fade,t)*(1.0-smoothstep(b-fade,b,t))
    _room_in=smoothstep(a,a+walk_len,t)*(1.0-smoothstep(b-walk_len,b,t))
    _room_out=t>b-walk_len
    _room_moving=t<a+walk_len or _room_out
    var k:=cached_index
    while k>0 and float(points[k][2])>a+.0001:k-=1
    while k>0:
        var direction:=foot-screen_points[k-1]
        if direction.length_squared()>2:
            _room_turn=Lobby.turn_for_heading(direction)
            break
        k-=1

func _sync_camera() -> void:
    var base_zoom:=FOLLOW_ZOOM if local_camera else 1.0
    _map_view_scale=lerpf(base_zoom,3.15,_room_push)
    var extent:=VIEW.size*_map_view_scale
    _map_view_offset=(VIEW.size*.5-foot*_map_view_scale).clamp(VIEW.size-extent,Vector2.ZERO).round()
    if is_instance_valid(player):
        var indoors:=Lobby.project(Lobby.ENTRY.lerp(Lobby.LINGER,_room_in),_room_turn)
        player.position=replay_screen_position().lerp(indoors,_room_alpha).round()
        player.scale=Vector2.ONE * (_actor_world_scale * lerpf(_map_view_scale,3.15,_room_alpha))

# Use the baked projection, with a small readability floor. Historical saves
# without projection metadata get the same look without regenerating the map.
static func actor_world_scale(data: Dictionary, texture_y: float) -> float:
    var projection: Variant=data.get("vertical_pixels_per_metre",0)
    var fallback:=sqrt(1.5)*0.5 if str(data.get("art_source","")).begins_with("tinyworlds-") else 0.8
    var ppm:=fallback
    if (projection is int or projection is float) and is_finite(float(projection)) and float(projection)>0:
        ppm=float(projection)
    var visible_frame:=clampf(ppm*texture_y*WALK_HEIGHT_M, MIN_WALK_FRAME_PX, MAX_WALK_FRAME_PX)
    return visible_frame / WALK_FRAME_PX

func travel_tick(t:float,moving:bool) -> void:
    travel_playing=moving
    _position_at(t)
    queue_redraw()

func _process(dt: float) -> void:
    if external_clock: return
    elapsed += dt
    playback.update(dt)
    _position_at(playback.current_time)
    if is_instance_valid(_event_hud): _event_hud.update(_events,playback.current_time)
    total_frames += 1
    if covered:
        obscured_frames += 1
    slider.set_value_no_signal(playback.current_time)
    pause_button.text = "暂停" if playback.is_playing else "播放"
    speed_button.text = "×%.2f" % playback.play_speed
    queue_redraw()

func _draw() -> void:
    if base == null:
        return
    draw_set_transform(_map_view_offset, 0.0, Vector2.ONE * _map_view_scale)
    draw_texture_rect(base, VIEW, false)
    var ui_scale:=maxf(1.0,_map_view_scale) if showcase_style else 1.0
    if screen_points.size() >= 2:
        draw_polyline(screen_points, Color("#303b37") if showcase_style else Color("#213e42"), (4.2 if showcase_style else 7.0)/ui_scale, showcase_style)
        draw_polyline(screen_points, Color("#e7ce8b") if showcase_style else Color("#f6d998"), (1.8 if showcase_style else 3.0)/ui_scale, showcase_style)
        var traveled:=PackedVector2Array()
        for i in range(cached_index+1): traveled.append(screen_points[i])
        traveled.append(foot)
        draw_polyline(traveled, Color("#d8f0bf") if showcase_style else ICE, (1.8 if showcase_style else 3.0)/ui_scale, showcase_style)
    draw_texture_rect(foreground, VIEW, false)
    for p in overs:
        draw_circle(p, (1.25 if showcase_style else 2.1)/ui_scale, Color(0.79,0.91,0.75,0.70) if showcase_style else Color(0.62,0.99,1.0,0.80))
    if showcase_style:
        # Map artwork is zoomed. UI text remains full-resolution and screen-sized.
        draw_set_transform(Vector2.ZERO)
        for i in range(named_stops.size()):
            var item:Array=named_stops[i]
            var world:=Vector2(float(item[1]),float(item[2]))*_texture_scale
            var a:=world*_map_view_scale+_map_view_offset
            if not Rect2(36,117,1208,559).has_point(a): continue
            var name:String=item[0]
            if name=="总校附近太白路": name="总校附近 · 太白路"
            if name=="红星校区附近府河西街": name="红星校区附近 · 府河西街"
            var size:=font.get_string_size(name,HORIZONTAL_ALIGNMENT_LEFT,-1,15)
            var label_lift:=56.0 if _npc_name!="" and a.distance_to(replay_screen_position())<55.0 else 30.0
            var chip:=Rect2(clampf(a.x-size.x/2-7,36,1244-size.x-14),a.y-label_lift,size.x+14,22)
            draw_circle(a,5.0,CAP)
            draw_circle(a,2.8,Color("#c3e1ac") if i==0 else GOLD)
            draw_rect(chip,Color(0.08,0.14,0.17,0.92))
            draw_string(font,chip.position+Vector2(7,16),name,HORIZONTAL_ALIGNMENT_LEFT,-1,15,Color("#f2eee0"))
    else:
        draw_circle(screen_points[0], 7.0, CAP)
        draw_circle(screen_points[0], 4.0, Color("#81e9af"))
        draw_circle(screen_points[-1], 8.0, CAP)
        draw_circle(screen_points[-1], 4.6, GOLD)
        for item in named_stops:
            var a := Vector2(float(item[1]), float(item[2])) * _texture_scale
            var name: String = item[0]
            var label_size := font.get_string_size(name,HORIZONTAL_ALIGNMENT_LEFT,-1,18)
            draw_circle(a, 7.0, CAP)
            draw_circle(a, 3.7, GOLD)
            var chip := Rect2(a.x-label_size.x/2-9, a.y-40, label_size.x+18, 26)
            draw_rect(chip, Color("#14262d"))
            draw_string(font, Vector2(chip.position.x+9,chip.position.y+19), name,HORIZONTAL_ALIGNMENT_LEFT,-1,18,Color.WHITE)
    # Locator is drawn in view space so it stays readable without becoming huge
    # in local view. It is after the foreground, even when the body is obscured.
    var marker := replay_screen_position()
    draw_set_transform(Vector2.ZERO)
    if travel_mode=="walking" or covered:
        var radius := 7.0 if covered else 5.5
        draw_circle(marker, radius, CAP, false, 3.5, true)
        draw_circle(marker, radius, ICE if covered else GOLD, false, 1.5, true)
    var vehicle_scale := _actor_world_scale * _map_view_scale
    var east := _travel_heading.x>=0.0
    if travel_mode=="bicycling":
        var phase := int(floor(_scene_time*7.0))%2 if _travel_heading.length_squared()>.2 else 0
        Pixels.paint(self,Pixels.rider(phase),marker+Vector2(0,2),vehicle_scale*WALK_FRAME_PX/float(Walker.FRAME_SIZE.x),east)
    elif travel_mode=="driving":
        Pixels.paint(self,Pixels.CAR,marker+Vector2(0,3),vehicle_scale*1.15,east)
    if _room_alpha>.001:
        Lobby.paint(self,font,_room_turn,_room_alpha)
        draw_circle(Lobby.project(Lobby.ENTRY.lerp(Lobby.LINGER,_room_in),_room_turn),5.5,Color(1.,.85,.56,_room_alpha),false,1.1,true)
    if _npc_name!="" and (_room_alpha>.65 or travel_mode=="walking"):
        var anchor:Vector2=player.position if _room_alpha>.65 else marker
        var side:=1.0 if anchor.x<1190.0 else -1.0
        var gap:=maxf(13.0,40.0*vehicle_scale)
        var npc_at:=anchor+Vector2(gap*side,3)
        var direction := "left" if side>0 else "right"
        Pixels.paint(self,Pixels.person(_npc_name,direction),npc_at,vehicle_scale*WALK_FRAME_PX/float(Walker.FRAME_SIZE.x))
    var headline:="万达大厅 · 室内示意" if _room_alpha>.52 else city_name+" · "+("像素回放" if stage_caption.is_empty() else stage_caption)
    var title_width:=font.get_string_size(headline,HORIZONTAL_ALIGNMENT_LEFT,-1,26).x
    draw_style_box(_pill(Color("#11242d")),Rect2(26,23,clampf(title_width+40,279,610),91))
    draw_string(font,Vector2(47,53),"LIFELOG RPG",HORIZONTAL_ALIGNMENT_LEFT,-1,14,ICE)
    draw_string(font,Vector2(47,91),headline,HORIZONTAL_ALIGNMENT_LEFT,560,26,Color.WHITE)
    draw_style_box(_pill(Color("#11242d")),Rect2(1041,26,214,41))
    draw_string(font,Vector2(1061,53),"%s · %.2f km" % [{"walking":"步行","bicycling":"骑车","driving":"开车"}.get(travel_mode,"路线"),meters/1000.0],HORIZONTAL_ALIGNMENT_LEFT,-1,17,Color.WHITE)
    if external_clock:
        var src:="OSM"
        if not building_release.is_empty(): src+=" · Overture"
        if not height_layer.is_empty(): src+=" · CNBH-10m"
        if has_terrain: src+=" · 地形 Mapzen / AWS"
        if not height_summary.is_empty(): src+=" · "+height_summary
        draw_string(font,Vector2(45,105),src,HORIZONTAL_ALIGNMENT_LEFT,-1,11,Color("#aec2c5"))
        return
    draw_style_box(_pill(Color("#11242d")),Rect2(24,695,1232,71))
    draw_string(font,Vector2(995,732),"%05.1f / %.1f 秒" % [playback.current_time,duration],HORIZONTAL_ALIGNMENT_LEFT,-1,17,Color.WHITE)
    var attribution := "地图数据 © OpenStreetMap contributors · 离线生成"
    if overture_ocean or not building_release.is_empty() or art_source in ["tinyworlds-regional-original","tinyworlds-westlake-original"]:
        attribution = "© OpenStreetMap contributors · Overture Maps Foundation"
    if not height_layer.is_empty(): attribution += " · CNBH-10m 楼高估算"
    if surface_profile=="jining-showcase":
        attribution="© OpenStreetMap contributors · Overture · ESA WorldCover · CNBH 估算"
    elif surface_profile=="regional-esa":
        attribution += " · ESA WorldCover 2021 · Tinyworlds"
    elif surface_profile=="regional-osm":
        attribution += " · OSM 地表 · Tinyworlds" if overture_ocean else " · 仅 OSM 地表 · Tinyworlds"
    elif art_source.begins_with("tinyworlds-"): attribution += " · Tinyworlds 原画"
    if has_terrain: attribution += " · 地形 Mapzen / AWS"
    if not height_summary.is_empty(): attribution += " · "+height_summary
    draw_string(font,Vector2(316,751),attribution,HORIZONTAL_ALIGNMENT_LEFT,-1,12,Color("#aec2c5"))

func _pill(color:Color) -> StyleBoxFlat:
    var sb:=StyleBoxFlat.new()
    sb.bg_color=color
    sb.border_color=Color("#64848a")
    sb.set_border_width_all(1)
    sb.set_corner_radius_all(14)
    return sb

func _controls() -> void:
    canvas=CanvasLayer.new()
    add_child(canvas)
    pause_button=_button("暂停",Vector2(44,709),Vector2(86,42),func():
        if playback.is_finished(): playback.reset()
        else: playback.toggle()
    )
    _button("重播",Vector2(139,709),Vector2(78,42),func(): playback.reset())
    speed_button=_button("×1",Vector2(227,709),Vector2(77,42),func():
        playback.set_speed(1.0 if playback.play_speed >= 4 else playback.play_speed*2)
    )
    _button("返回路线",Vector2(1138,708),Vector2(118,42),func(): return_requested.emit())
    camera_button=_button("镜头：全景",Vector2(889,26),Vector2(139,41),func(): set_local_camera(not local_camera))
    camera_button.toggle_mode=true
    camera_button.tooltip_text="点击或按 C，在全景和局部跟随之间切换"
    slider=HSlider.new()
    slider.position=Vector2(320,709)
    slider.size=Vector2(650,31)
    slider.max_value=30
    slider.step=0.01
    slider.add_theme_color_override("grabber_color",GOLD)
    slider.value_changed.connect(func(t: float): playback.seek_to(t))
    canvas.add_child(slider)

func _button(s: String, p: Vector2, sz: Vector2, f: Callable) -> Button:
    var b:=Button.new()
    b.text=s
    b.position=p
    b.size=sz
    b.add_theme_stylebox_override("normal",_pill(Color("#243c49")))
    b.add_theme_stylebox_override("hover",_pill(Color("#385867")))
    b.add_theme_stylebox_override("pressed",_pill(Color("#1b2d37")))
    b.add_theme_font_override("font",font)
    b.add_theme_font_size_override("font_size",17)
    b.pressed.connect(f)
    canvas.add_child(b)
    return b

func _unhandled_key_input(event: InputEvent) -> void:
    if external_clock: return
    if event is InputEventKey and event.pressed and not event.echo:
        match event.keycode:
            KEY_SPACE:
                if playback.is_finished(): playback.reset()
                else: playback.toggle()
            KEY_R: playback.reset()
            KEY_C: set_local_camera(not local_camera)
            KEY_ESCAPE: return_requested.emit()
            KEY_RIGHT: playback.seek_to(playback.current_time+3.0)
            KEY_LEFT: playback.seek_to(playback.current_time-3.0)
