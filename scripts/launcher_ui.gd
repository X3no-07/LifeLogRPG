extends Control
# Life Log RPG - 启动器（Apple Design + 液态玻璃重做，基于新 main 5b56fa2）
#
# 设计来源：Apple WWDC《Designing Fluid Interfaces》
#   - 按压反馈：pointer-down 瞬间缩到 0.97，松开弹簧回弹（TRANS_SPRING）
#   - 可打断：每次动效先杀掉旧 tween，从当前画面值接着播，不锁输入
#   - 半透明材质：表单卡片、输入框、按钮、地图预览全是液态玻璃
#     （scripts/glass.gdshader：SCREEN_TEXTURE 模糊 + 边缘折射 + 顶部亮边），
#     浮在手绘底纹之上，背后的点阵和楼块在玻璃边缘看得见折弯；
#     hyalite 是网页的，Godot 里没有，这里用 canvas_item shader 做同样感觉
#   - 字体：系统默认字体，层级靠字号 + 字距（大标题字距收紧 -2）
#   - 入场：标题区和表单卡片弹簧弹入（阻尼默认临界）
#
# 只改 UI，不碰逻辑：信号、成员名、方法名、行为全保留，launcher.gd 不用改。
# 覆盖的功能：日记、城市/秒数、路线确认（改出行方式/搜索/插入/替换/
# 上移/下移/删除）、地图选点（缩放/拖动/取名/保存为常用）、历史存档重播。
# 竖屏坑（上一轮修过）：项目开了 viewport 拉伸（aspect=keep），逻辑视口永远是
# 1280×782，所以竖排判断看物理窗口尺寸（get_window().size），不是逻辑宽度；
# 竖排时整个地图预览面板都藏掉，不然表单底部会被截。

const LEG_KEYS := ["walking","bicycling","driving","bus","subway","train","choose"]
const LEG_LABELS := ["步行","骑车","开车","公交","地铁","火车","请选择"]
var mode_picker: OptionButton
signal run_requested(diary: String, duration: float, city: String)
signal cancel_requested
signal cross_region_requested
signal history_requested
signal history_replay_requested(job: String)
signal history_delete_requested(job: String)
signal region_delete_requested(area: String, pack_id: String)
signal search_requested(query: String)
signal review_approved(places: Array)
signal regional_download_requested(details: Dictionary)
signal region_search_requested(query: String, region: String, center: Array)
signal local_places_requested(label: String)
signal pin_map_requested(focus: Dictionary)
signal local_map_requested(area: String, focus: Dictionary)
signal pin_added(point: Dictionary, remember: bool)
signal world_create_requested(city: String)
signal world_continue_requested(city: String)
var world_create_button: Button
var world_continue_button: Button
var world_hint: Label
const OLD_INK := Color("#13232c")
const SKY := Color("#64B5FF")
const BLUE := Color("#0A84FF")
const ERROR := Color("#ffad9e")

# 背景模式开关：dusk（默认黄昏）| night（深蓝夜底）| light（浅色）| realmap（真地图）| minimal（深色极简）| sunny（晴）| rainy（雨）| cloudy（阴）| snowy（雪）
# 出备选图时用环境变量 LIFELOG_BACKDROP 覆盖；不设就用下面这个默认值。
const BACKDROP_MODE := "dusk"
var _classic_style := false
const OLD_MINT := Color("#97debd")
const GOLD := Color("#f4d17d")
var _backdrop_mode := BACKDROP_MODE
var _realmap_tex: Texture2D = null

# 调色板（按背景模式切换，_apply_palette() 在 _ready() 开头设好）：
# 深色是默认值；浅色模式用浅底 + 深字。
var NIGHT := Color("#101c23")
var PANEL := Color("#172a33")
var FIELD := Color("#14242d")
var EDGE := Color("#36515b")
var WHITE := Color("#f2eee2")
var MUTED := Color("#adc0c1")
const SHANGHAI := "下午先去豫园逛了逛，接着走到外滩看黄浦江，最后沿南京东路步行街走到了人民广场。"
const JINING := "从济宁测试点步行到济宁太白路万达广场。"
const HANGZHOU := "下午先去雷峰塔，沿西湖边走到柳浪闻莺歇了一会儿，最后逛了钱王祠。"

# --- 玻璃（启动器与当前回放界面的配色一致） ---
const GLASS_SHADER := preload("res://scripts/glass.gdshader")
var GLASS_TINT := Color(0.07, 0.11, 0.15, 0.42)
var GLASS_TINT_STRONG := Color(0.06, 0.10, 0.13, 0.55)
var FIELD_FILL := Color(0.07, 0.11, 0.14, 0.55)
var FIELD_EDGE := Color(1, 1, 1, 0.22)
const FIELD_EDGE_FOCUS := Color("#0A84FF")
var TEXT_MAIN := Color("#f2eee2")
var TEXT_MUTED := Color("#c0cdd1")
var BTN_FILL := Color(1, 1, 1, 0.10)
var BTN_FILL_HOVER := Color(1, 1, 1, 0.18)
var BTN_FILL_PRESSED := Color(1, 1, 1, 0.30)
var BTN_EDGE := Color(1, 1, 1, 0.28)

var diary: TextEdit
var city: OptionButton
var status: Label
var history_view: VBoxContainer
var history_button: Button
var history_list: ItemList
var history_status: Label
var history_play: Button
var history_delete: Button
var _delete_map_button: Button
var history_entries: Array = []
var button: Button
var cancel: Button
var duration: SpinBox
var form_stage: Control
var example_button: Button
var hint: Label
var _form_views: VBoxContainer
var review_columns: BoxContainer
var view_motion: Tween
var _layout: BoxContainer
var _intro: VBoxContainer
var _illustration: Control
var _form: PanelContainer
var review: Control
var route_list: ItemList
var found_list: ItemList
var query_box: LineEdit
var review_message: Label
var review_note: Label
var add_place: Button
var replace_place: Button
var do_search: Button
var accept_route: Button
var go_up: Button
var go_down: Button
var remove_place: Button
var leave_review: Button
var places: Array = []
var found: Array = []
var spin: ProgressBar
var busy := false
var previous_example := SHANGHAI
var _no_presets := false
const PinPicker=preload("res://scripts/pin_picker.gd")
var pin_view: VBoxContainer
var pin_canvas: Control
var pin_name: LineEdit
var pin_keep: CheckBox
var pin_confirm: Button
var pin_help: Label
var pin_open: Button
var pin_point: Dictionary = {}
var _backdrop: Control
var _preview_panel: PanelContainer
var _glass_rects: Array[ColorRect] = []
var _press_tweens: Dictionary = {}
var _last_window_size := Vector2i.ZERO

# 按背景模式设调色板；在 _ready() 最开头跑，建 UI 之前颜色就定好了。
func _apply_palette() -> void:
    var env_mode := OS.get_environment("LIFELOG_BACKDROP").strip_edges().to_lower()
    _classic_style = env_mode == "classic"
    if env_mode in ["dusk", "night", "light", "realmap", "minimal", "sunny", "rainy", "cloudy", "snowy"]:
        _backdrop_mode = env_mode
    # 亮底模式都走浅色调色板（深字 + 白玻璃），字在亮天上才看得清；雨是暗底，不用换。
    if _backdrop_mode in ["light", "sunny", "cloudy", "snowy"]:
        NIGHT = Color("#F2F2F7")
        PANEL = Color("#FFFFFF")
        FIELD = Color("#E9E9EE")
        EDGE = Color(0, 0, 0, 0.15)
        WHITE = Color("#1C1C1E")
        MUTED = Color("#6C6C70")
        TEXT_MAIN = Color("#1C1C1E")
        TEXT_MUTED = Color("#6C6C70")
        GLASS_TINT = Color(1, 1, 1, 0.45)
        GLASS_TINT_STRONG = Color(1, 1, 1, 0.60)
        FIELD_FILL = Color(1, 1, 1, 0.55)
        FIELD_EDGE = Color(0, 0, 0, 0.18)
        BTN_FILL = Color(0, 0, 0, 0.07)
        BTN_FILL_HOVER = Color(0, 0, 0, 0.12)
        BTN_FILL_PRESSED = Color(0, 0, 0, 0.20)
        BTN_EDGE = Color(0, 0, 0, 0.22)
    if _backdrop_mode == "realmap":
        var texture_path := "res://assets/backdrop_map_blur.png"
        if ResourceLoader.exists(texture_path, "Texture2D"):
            _realmap_tex = load(texture_path) as Texture2D
        if _realmap_tex == null:
            _backdrop_mode = BACKDROP_MODE


func _ready() -> void:
    _no_presets=OS.has_feature("no_presets") or FileAccess.file_exists(_runtime_dir().path_join("no-presets"))
    if _no_presets: previous_example=""
    _apply_palette()
    set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    var app_theme := Theme.new()
    app_theme.default_font_size = 16
    app_theme.default_font = load("res://assets/NotoSansSC-subset.ttf")
    app_theme.set_color("font_color", "Label", WHITE)
    theme = app_theme
    get_viewport().size_changed.connect(_refresh_glass_screen_size)
    # 注意：项目是 viewport 拉伸，逻辑视口永远是 1280×782，改窗口大小时
    # viewport 的 size_changed 不触发；竖排判断要看物理窗口，所以这里
    # 连窗口的 size_changed（上一轮竖屏布局不触发就是这个坑）。
    get_window().size_changed.connect(_resize_layout)

    # 底纹：深色夜底 + 点阵 + 淡楼块，给玻璃留折射的东西。
    _backdrop = Control.new()
    _backdrop.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _backdrop.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    _backdrop.draw.connect(_draw_backdrop)
    _backdrop.resized.connect(_backdrop.queue_redraw)
    add_child(_backdrop)

    var scroll := ScrollContainer.new()
    scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    add_child(scroll)
    scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)

    var margins := MarginContainer.new()
    margins.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    margins.size_flags_vertical = Control.SIZE_EXPAND_FILL
    margins.add_theme_constant_override("margin_left", 28)
    margins.add_theme_constant_override("margin_right", 28)
    margins.add_theme_constant_override("margin_top", 28)
    margins.add_theme_constant_override("margin_bottom", 28)
    scroll.add_child(margins)
    var center := CenterContainer.new()
    margins.add_child(center)
    _layout = BoxContainer.new()
    center.add_child(_layout)

    _build_intro()
    _build_form()
    resized.connect(_resize_layout)
    _resize_layout()
    diary.text=previous_example
    if _no_presets:
        _switch_city(city.selected)
    elif "--jining-demo" in OS.get_cmdline_user_args():
        city.select(2)
        _switch_city(2)
    _build_review()
    _build_pin_view()
    _build_history()
    set_busy(false)
    _last_window_size = get_window().size
    call_deferred("_play_entrance")


func _process(_delta: float) -> void:
    # 窗口尺寸兜底：有些环境（无窗口管理器的 Xvfb、个别平台）改窗口大小
    # 不触发 size_changed 信号，那就每帧比一次尺寸，变了就重排。
    # 只是比一个 Vector2，开销忽略不计。
    var ws := get_window().size
    if ws != _last_window_size:
        _last_window_size = ws
        _resize_layout()


func _build_intro() -> void:
    _intro = VBoxContainer.new()
    _intro.size_flags_vertical = Control.SIZE_SHRINK_CENTER
    _intro.add_theme_constant_override("separation", 14)
    _layout.add_child(_intro)
    var title := _label("Life Log RPG", 46, WHITE)
    title.add_theme_constant_override("font_spacing", -2)
    _intro.add_child(title)
    var subtitle := _label("把真实路线和生活日记变成像素回放。", 17, MUTED)
    subtitle.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _intro.add_child(subtitle)

    # 地图预览：玻璃面板 + 透明底手绘路线（玻璃在后，路线在前）。
    _preview_panel = _glass_panel(14.0, GLASS_TINT)
    _preview_panel.custom_minimum_size = Vector2(0, 206)
    _intro.add_child(_preview_panel)
    _illustration = Control.new()
    _illustration.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _illustration.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    _illustration.draw.connect(_draw_route_preview)
    _illustration.resized.connect(_illustration.queue_redraw)
    _preview_panel.add_child(_illustration)

func _build_world_row(parent: Control) -> void:
    var row := HBoxContainer.new()
    row.add_theme_constant_override("separation", 12)
    parent.add_child(row)
    world_create_button = _button("创建世界 · 自由探索")
    world_create_button.tooltip_text = "用当前选中的已下载地图生成可自由探索的双世界像素街区"
    world_create_button.pressed.connect(func(): world_create_requested.emit(_city_value(city.selected)))
    row.add_child(world_create_button)
    world_continue_button = _button("继续游戏")
    world_continue_button.tooltip_text = "回到这个街区上次离开的地方"
    world_continue_button.pressed.connect(func(): world_continue_requested.emit(_city_value(city.selected)))
    row.add_child(world_continue_button)
    world_hint = _label("双世界自由探索：下载地图后创建世界，从家里出门。", 13, MUTED)
    row.add_child(world_hint)


func _build_form() -> void:
    _form = _glass_panel(18.0, GLASS_TINT_STRONG)
    _form.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _layout.add_child(_form)

    # 玻璃面板用空 stylebox（无内边距），这里补回原来 28/25 的内容边距，
    # 不然标题和输入框会贴着玻璃边。
    var form_margins := MarginContainer.new()
    form_margins.add_theme_constant_override("margin_left", 28)
    form_margins.add_theme_constant_override("margin_right", 28)
    form_margins.add_theme_constant_override("margin_top", 25)
    form_margins.add_theme_constant_override("margin_bottom", 25)
    _form.add_child(form_margins)

    _form_views=VBoxContainer.new()
    form_margins.add_child(_form_views)
    var body := VBoxContainer.new()
    form_stage=body
    body.add_theme_constant_override("separation", 14)
    _form_views.add_child(body)
    _build_region_downloader()
    var top_row:=HBoxContainer.new()
    body.add_child(top_row)
    var form_title := _label("生成回放",30,WHITE)
    form_title.add_theme_constant_override("font_spacing", -1)
    top_row.add_child(form_title)
    top_row.add_child(_spacer())
    history_button=_button("历史存档")
    history_button.pressed.connect(func(): history_requested.emit())
    top_row.add_child(history_button)
    var cross_button:=_button("跨地区回放")
    cross_button.pressed.connect(func(): cross_region_requested.emit())
    top_row.add_child(cross_button)
    var map_download_button:=_button("下载地图")
    map_download_button.pressed.connect(_open_region_downloader)
    top_row.add_child(map_download_button)
    hint=_label("输入日记，识别地点并确认路线。",15,MUTED)
    hint.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    body.add_child(hint)

    diary=_text_area("下载地区地图后，输入你的路线日记。" if _no_presets else "例如：下午先去豫园，后来走到外滩。")
    diary.custom_minimum_size.y=116
    diary.text_changed.connect(_sync_submit)
    diary.text_changed.connect(_refresh_local_places)
    body.add_child(diary)

    var actions:=HBoxContainer.new()
    actions.add_theme_constant_override("separation",12)
    body.add_child(actions)
    actions.add_child(_label("地区地图" if _no_presets else "所在城市",15,WHITE))
    city=OptionButton.new()
    _reset_region_options()
    city.custom_minimum_size=Vector2(161,38)
    for state in ["normal","hover","pressed","disabled"]:
        city.add_theme_stylebox_override(state,_field_style(FIELD_EDGE))
    city.add_theme_color_override("font_color", WHITE)
    city.add_theme_color_override("font_hover_color", WHITE)
    city.add_theme_color_override("font_disabled_color", Color("#819295"))
    city.item_selected.connect(_switch_city)
    actions.add_child(city)
    actions.add_child(_label("回放秒数",15,WHITE))
    duration=SpinBox.new()
    duration.custom_minimum_size.x=84
    duration.min_value=5
    duration.max_value=120
    duration.value=30
    duration.get_line_edit().alignment=HORIZONTAL_ALIGNMENT_CENTER
    _style_line_edit(duration.get_line_edit())
    actions.add_child(duration)
    _delete_map_button=_button("删除地图")
    _delete_map_button.tooltip_text="删除当前选中的本机地图，不会删除回放"
    _delete_map_button.pressed.connect(_confirm_delete_map)
    _delete_map_button.hide()
    actions.add_child(_delete_map_button)
    var spacer:=Control.new()
    spacer.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    actions.add_child(spacer)
    example_button=_button("填入上海示例")
    example_button.pressed.connect(func():
        diary.text=previous_example
        _sync_submit()
    )
    actions.add_child(example_button)
    example_button.visible=not _no_presets
    _build_local_places(body)
    _build_world_row(body)

    button=_button("识别地点",true)
    button.custom_minimum_size.y=48
    button.pressed.connect(_submit)
    body.add_child(button)

    spin=ProgressBar.new()
    spin.custom_minimum_size.y=4
    spin.show_percentage=false
    spin.indeterminate=true
    spin.add_theme_stylebox_override("background",_surface(FIELD,FIELD,2,Vector2.ZERO))
    var progress_color := OLD_MINT if _classic_style else BLUE
    spin.add_theme_stylebox_override("fill",_surface(progress_color,progress_color,2,Vector2.ZERO))
    body.add_child(spin)
    status=_label("",15,MUTED)
    status.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    status.hide()
    body.add_child(status)
    cancel=_button("取消")
    cancel.pressed.connect(func(): cancel_requested.emit())
    body.add_child(cancel)

var _region_options: Array[Dictionary] = []
var _bundled_example_pins: Dictionary = {}
var _bundled_example_aliases: Dictionary = {}

func bundled_example_pins(city_name:String, diary_text:String) -> Array:
    # Pins are shipped with the app, not supplied by downloaded/user manifests.
    var pins:Array=_bundled_example_pins.get(city_name,[])
    var aliases: Dictionary=_bundled_example_aliases.get(city_name,{})
    return pins.filter(func(p):
        if diary_text.contains(str(p["name"])): return true
        for label in aliases:
            if aliases[label]==p["name"] and diary_text.contains(label): return true
        return false)


func _runtime_dir() -> String:
    if OS.has_feature("editor") or OS.get_name()=="Linux":
        var override_dir:=OS.get_environment("LIFELOG_DEMO_RUNTIME")
        return override_dir if not override_dir.is_empty() else ProjectSettings.globalize_path("res://")
    return OS.get_executable_path().get_base_dir().path_join("runtime")

func _region_offset() -> int:
    return 0 if _no_presets else 3

func _reset_region_options() -> void:
    city.clear()
    _region_options.clear()
    _bundled_example_pins.clear()
    _bundled_example_aliases.clear()
    var used:=["上海","杭州","济宁"]
    if not _no_presets:
        city.add_item("上海")
        city.add_item("杭州西湖")
        city.add_item("济宁任城 · 测试区")
        _read_region_options(city,_runtime_dir().path_join("data"),used,true)
    _read_region_options(city,"user://map-packs",used)
    if city.item_count==0:
        city.add_item("请先下载地区地图")
    city.select(0)

func _read_region_options(menu:OptionButton,data_dir:String,used:Array,bundled:bool=false) -> void:
    var file:=FileAccess.open(data_dir.path_join("regions.json"),FileAccess.READ)
    if file==null or file.get_length()>65536: return
    var data:Variant=JSON.parse_string(file.get_as_text())
    if not data is Dictionary or not data.get("regions") is Array: return
    var valid_id:=RegEx.create_from_string("^[a-z][a-z0-9-]{0,38}$")
    for entry in data["regions"]:
        if not entry is Dictionary: continue
        var key:Variant=entry.get("city")
        var id:Variant=entry.get("id")
        if not key is String or key.strip_edges().is_empty() or key.length()>24 or key in used: continue
        if not id is String or valid_id.search(id)==null: continue
        if not FileAccess.file_exists(data_dir.path_join("regions/"+id+".osm.gz")): continue
        used.append(key)
        if bundled and entry.get("example_pins") is Array:
            var safe:Array=[]
            for point in entry["example_pins"].slice(0,8):
                if not point is Dictionary: continue
                var label:Variant=point.get("name")
                var osm:Variant=point.get("osm")
                var lon:Variant=point.get("lon")
                var lat:Variant=point.get("lat")
                if label is String and label.length() in range(2,37) and osm is String and osm.is_valid_int() and (lon is float or lon is int) and (lat is float or lat is int):
                    safe.append({"name":label,"osm":osm,"kind":"pin","category":"user_pin","lon":lon,"lat":lat})
            _bundled_example_pins[key]=safe
            var aliases: Variant=entry.get("example_aliases")
            if aliases is Dictionary and aliases.size()<=20:
                var valid: Dictionary={}
                for label in aliases:
                    if label is String and label.length() in range(4,61) and aliases[label] is String:
                        valid[label]=aliases[label]
                _bundled_example_aliases[key]=valid
        _region_options.append(entry.merged({"downloaded_here":not bundled},true))
        menu.add_item(str(entry.get("title",key)).substr(0,40))
        if _region_options.size()>=100: break

func _city_value(i:int) -> String:
    if i<0: return ""
    var offset:=_region_offset()
    if i<offset: return ["上海","杭州","济宁"][i]
    var j:=i-offset
    return str(_region_options[j]["city"]) if j<_region_options.size() else ""

func _sync_remove_map() -> void:
    if not is_instance_valid(_delete_map_button): return
    var idx:=city.selected-_region_offset()
    _delete_map_button.visible=idx>=0 and idx<_region_options.size() and bool(_region_options[idx].get("downloaded_here",false))
    _delete_map_button.disabled=busy


func _confirm_remove(title:String, details:String, action:Callable) -> void:
    var popup:=ConfirmationDialog.new()
    popup.title=title
    popup.dialog_text=details
    popup.ok_button_text="删除"
    popup.cancel_button_text="取消"
    add_child(popup)
    popup.confirmed.connect(func():
        popup.queue_free()
        if not busy: action.call())
    popup.canceled.connect(popup.queue_free)
    popup.popup_centered(Vector2i(490,160))


func _confirm_delete_map() -> void:
    if busy or not _delete_map_button.visible: return
    var area:=_city_value(city.selected)
    if area.is_empty(): return
    var pack_id:=str(_region_options[city.selected-_region_offset()]["id"])
    _confirm_remove("删除地图","将「%s」的地图移入本机归档？已有回放会保留，但重新生成这里的路线需要再下载。" % area,
        func(): region_delete_requested.emit(area,pack_id))


func show_deleted_region(area:String) -> void:
    _reset_region_options()
    if _local_places_city==area:
        _local_places_city=""
        _local_places.clear()
        _visible_local_places.clear()
        _local_origin={}
        _local_end={}
        _local_generated=""
        _local_pick_state.text=""
        _local_place_list.clear()
    _switch_city(city.selected)
    show_status("已删除「%s」的本机地图，历史回放未改动。" % area)


func _switch_city(i:int) -> void:
    _sync_remove_map()
    var old_example:=previous_example
    _update_local_context(_city_value(i))
    if _no_presets:
        previous_example=""
        hint.text="没有预装地图。请先点击「下载地图」。" if _city_value(i).is_empty() else "使用已下载的地图。"
        _sync_submit()
        return
    if i>=0 and i<3:
        previous_example=[SHANGHAI,HANGZHOU,JINING][i]
        example_button.text=["填入上海示例","填入西湖示例","填入济宁步行示例"][i]
        hint.text=["输入日记，识别地点并确认路线。","杭州仅覆盖西湖区域。输入日记后可确认路线。","济宁仅覆盖任城试验区域。地点以离线地图的标注为准。"][i]
    else:
        previous_example=str(_region_options[i-3].get("example","")).substr(0,600)
        if previous_example.is_empty() and _city_value(i)=="南京夫子庙":
            previous_example="从南京夫子庙步行到江南贡院。"
        example_button.text="填入地区示例"
        hint.text="使用已下载的地图。"
    example_button.disabled=previous_example.is_empty()
    if diary.text==old_example:
        diary.text=previous_example
    _sync_submit()

func _sync_submit() -> void:
    if is_instance_valid(button):
        button.disabled=busy or _city_value(city.selected).is_empty() or diary.text.strip_edges().is_empty() or diary.text.length()>600

func _submit() -> void:
    if busy or review.visible or pin_view.visible or history_view.visible: return
    var text:=diary.text.strip_edges()
    if text.is_empty() or text.length()>600:
        show_status("请输入一段 600 字以内的日记。",true)
        return
    var area:=_city_value(city.selected)
    if area.is_empty():
        show_status("请先下载或选择地区地图。",true)
        return
    duration.apply()
    run_requested.emit(text,duration.value,area)

func set_busy(b:bool) -> void:
    busy=b
    diary.editable=not b
    city.disabled=b
    _sync_remove_map()
    if is_instance_valid(_region_search_button): _region_search_button.disabled=b
    if is_instance_valid(_region_search_query): _region_search_query.editable=not b
    if is_instance_valid(_region_scope_field): _region_scope_field.editable=not b
    if is_instance_valid(_region_use_button): _region_use_button.disabled=b or _region_candidate_list.get_selected_items().is_empty()
    for pick in _place_pick_buttons:
        pick.disabled=b or _local_place_list.get_selected_items().is_empty()
    if is_instance_valid(_local_map_button): _local_map_button.disabled=b
    duration.editable=not b
    example_button.disabled=b or previous_example.is_empty()
    history_button.disabled=b
    cancel.visible=b
    spin.visible=b
    button.text="正在识别…" if b else "识别地点"
    _sync_submit()
    _review_buttons()

func show_status(message:String,error:bool=false) -> void:
    status.text=message
    status.visible=not message.is_empty()
    status.add_theme_color_override("font_color",ERROR if error else MUTED)

func _unhandled_key_input(event:InputEvent) -> void:
    if event is InputEventKey and event.pressed and not event.echo:
        if event.keycode==KEY_ESCAPE and history_view.visible:
            _close_history()
            get_viewport().set_input_as_handled()
        elif event.keycode==KEY_ESCAPE and pin_view.visible:
            _close_pin_view()
            get_viewport().set_input_as_handled()
        elif event.keycode==KEY_ESCAPE and review.visible:
            _leave_review()
            get_viewport().set_input_as_handled()
        elif (event.keycode==KEY_ENTER or event.keycode==KEY_KP_ENTER) and (event.ctrl_pressed or event.meta_pressed):
            if review.visible and not accept_route.disabled:
                review_approved.emit(places.duplicate(true))
            elif not review.visible and not history_view.visible:
                _submit()
            get_viewport().set_input_as_handled()

func _is_stacked() -> bool:
    # 物理窗口尺寸，不是逻辑宽度（见文件头竖屏坑）。
    var ws: Vector2 = get_window().size
    return ws.y > ws.x or ws.x < 855

func _resize_layout() -> void:
    var stacked := _is_stacked()
    _layout.vertical = stacked
    _layout.custom_minimum_size.x = maxf(0, minf(size.x - 60, 1080))
    _layout.add_theme_constant_override("separation", 23 if stacked else 42)
    _intro.custom_minimum_size.x = 0 if stacked else 326
    # 竖排时整个预览面板都藏掉，只藏里面的画布还会留一个空玻璃框占地方。
    _preview_panel.visible = not stacked
    if is_instance_valid(review_columns): review_columns.vertical=stacked
    if is_instance_valid(_intro) and _intro.size.x > 0:
        _intro.pivot_offset = _intro.size * 0.5
    if is_instance_valid(_form) and _form.size.x > 0:
        _form.pivot_offset = _form.size * 0.5


func _label(value: String, font_size: int, color: Color) -> Label:
    var node := Label.new()
    node.text = value
    node.add_theme_font_size_override("font_size", font_size)
    node.add_theme_color_override("font_color", color)
    return node


func _surface(fill: Color, border: Color, radius: int, padding: Vector2) -> StyleBoxFlat:
    var result := StyleBoxFlat.new()
    result.bg_color = fill
    result.border_color = border
    result.set_border_width_all(1)
    result.set_corner_radius_all(radius)
    result.content_margin_left = padding.x
    result.content_margin_right = padding.x
    result.content_margin_top = padding.y
    result.content_margin_bottom = padding.y
    return result


# 玻璃按钮：半透明药丸 + 亮边；主按钮是半透明蓝（玻璃蓝，不是不透明色块）。
func _button(value: String, primary: bool = false) -> Button:
    var node := Button.new()
    node.text = value
    node.custom_minimum_size.y = 39
    if _classic_style:
        _apply_classic_button(node, primary)
        _wire_press_feedback(node)
        return node
    var normal := Color(0.04, 0.52, 1.00, 0.92) if primary else BTN_FILL
    var foreground := WHITE if primary else TEXT_MAIN
    var edge := Color(1, 1, 1, 0.55) if primary else BTN_EDGE
    var padding := Vector2(14, 6)
    node.add_theme_stylebox_override("normal", _pill_style(normal, edge))
    node.add_theme_stylebox_override("hover", _pill_style(normal.lightened(0.10), Color(1, 1, 1, 0.45), 6, padding))
    node.add_theme_stylebox_override("pressed", _pill_style(BTN_FILL_PRESSED if not primary else Color(0.04, 0.52, 1.00, 0.75), Color(1, 1, 1, 0.55), 6, padding))
    node.add_theme_stylebox_override("disabled", _pill_style(Color(1, 1, 1, 0.05), Color(1, 1, 1, 0.12), 6, padding))
    node.add_theme_stylebox_override("focus", StyleBoxEmpty.new())
    for state in ["font_color", "font_hover_color", "font_focus_color"]:
        node.add_theme_color_override(state, foreground)
    node.add_theme_color_override("font_pressed_color", WHITE if primary else TEXT_MAIN)
    node.add_theme_color_override("font_disabled_color", Color("#819295"))
    _wire_press_feedback(node)
    return node


func _apply_classic_button(node: Button, primary: bool) -> void:
    var normal := GOLD if primary else Color("#203741")
    var foreground := OLD_INK if primary else WHITE
    var padding := Vector2(14, 6)
    node.add_theme_stylebox_override("normal", _surface(normal, normal if primary else EDGE, 6, padding))
    node.add_theme_stylebox_override("hover", _surface(normal.lightened(0.10), OLD_MINT, 6, padding))
    node.add_theme_stylebox_override("pressed", _surface(OLD_MINT, OLD_MINT, 6, padding))
    node.add_theme_stylebox_override("disabled", _surface(Color("#213239"), EDGE, 6, padding))
    for state in ["font_color", "font_hover_color", "font_focus_color"]:
        node.add_theme_color_override(state, foreground)
    node.add_theme_color_override("font_pressed_color", OLD_INK)
    node.add_theme_color_override("font_disabled_color", Color("#819295"))


func _pill_style(fill: Color, edge: Color, radius: int = 16, padding: Vector2 = Vector2(14, 6)) -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = fill
    style.border_color = edge
    style.set_border_width_all(1)
    style.set_corner_radius_all(radius)
    style.content_margin_left = padding.x
    style.content_margin_right = padding.x
    style.content_margin_top = padding.y
    style.content_margin_bottom = padding.y
    return style


# 玻璃输入框：半透明底 + 亮边；聚焦时亮边变蓝。
func _field_style(edge: Color) -> StyleBoxFlat:
    if _classic_style: return _surface(FIELD, EDGE if edge == FIELD_EDGE else OLD_MINT, 6, Vector2(10, 6))
    var style := StyleBoxFlat.new()
    style.bg_color = FIELD_FILL
    style.border_color = edge
    style.set_border_width_all(1)
    style.set_corner_radius_all(10)
    style.content_margin_left = 10
    style.content_margin_right = 10
    style.content_margin_top = 6
    style.content_margin_bottom = 6
    return style


func _text_area(placeholder: String) -> TextEdit:
    var node := TextEdit.new()
    node.placeholder_text = placeholder
    node.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
    node.custom_minimum_size.y = 99
    node.add_theme_stylebox_override("normal", _field_style(FIELD_EDGE))
    node.add_theme_stylebox_override("read_only", _field_style(FIELD_EDGE))
    node.add_theme_stylebox_override("focus", _field_style(FIELD_EDGE_FOCUS))
    node.add_theme_color_override("font_color", WHITE)
    node.add_theme_color_override("font_placeholder_color", MUTED)
    return node


func _style_line_edit(node: LineEdit) -> void:
    node.add_theme_stylebox_override("normal", _field_style(FIELD_EDGE))
    node.add_theme_stylebox_override("read_only", _field_style(FIELD_EDGE))
    node.add_theme_stylebox_override("focus", _field_style(FIELD_EDGE_FOCUS))
    node.add_theme_color_override("font_color", WHITE)


# 底纹：按背景模式画（见 _draw_backdrop_night / _light / _dusk / _realmap / _minimal）。
func _draw_backdrop() -> void:
    var size_rect := Rect2(Vector2.ZERO, _backdrop.size)
    if _classic_style:
        _backdrop.draw_rect(size_rect, NIGHT)
        return
    match _backdrop_mode:
        "light":
            _draw_backdrop_light(size_rect)
        "dusk":
            _draw_backdrop_dusk(size_rect)
        "sunny":
            _draw_backdrop_sunny(size_rect)
        "rainy":
            _draw_backdrop_rainy(size_rect)
        "cloudy":
            _draw_backdrop_cloudy(size_rect)
        "snowy":
            _draw_backdrop_snowy(size_rect)
        "realmap":
            _draw_backdrop_realmap(size_rect)
        "minimal":
            _draw_backdrop_minimal(size_rect)
        _:
            _draw_backdrop_night(size_rect)


# 深蓝夜底（默认）：夜底 + 点阵 + 淡楼块，给玻璃留折射的东西。
# 注意：背景里不画蓝路线——蓝线穿过表单玻璃时，折射会把它弯成一道
# 假边界（上一轮实测）。蓝线只留在左边的地图预览里。
func _draw_backdrop_night(size_rect: Rect2) -> void:
    _backdrop.draw_rect(size_rect, NIGHT)
    # 两处微光：右上淡蓝、左下淡青蓝。
    _backdrop.draw_circle(Vector2(size_rect.size.x * 0.88, size_rect.size.y * 0.12), 190, Color(0.04, 0.52, 1.00, 0.045))
    _backdrop.draw_circle(Vector2(size_rect.size.x * 0.08, size_rect.size.y * 0.92), 220, Color(0.39, 0.71, 1.00, 0.05))
    # 点阵。
    var step := 26.0
    var y := 13.0
    while y < size_rect.size.y:
        var x := 13.0
        while x < size_rect.size.x:
            _backdrop.draw_circle(Vector2(x, y), 1.0, Color("#1d333d"))
            x += step
        y += step
    # 淡楼块（按屏占比摆，缩放自适应）。
    var w := size_rect.size.x
    var h := size_rect.size.y
    for roof in [
        Rect2(w * 0.06, h * 0.62, w * 0.10, h * 0.14),
        Rect2(w * 0.20, h * 0.74, w * 0.08, h * 0.11),
        Rect2(w * 0.84, h * 0.55, w * 0.09, h * 0.13),
        Rect2(w * 0.68, h * 0.80, w * 0.11, h * 0.09),
    ]:
        _backdrop.draw_rect(Rect2(roof.position + Vector2(0, 5), roof.size), Color(0.20, 0.28, 0.29, 0.5))
        _backdrop.draw_rect(roof, Color(0.31, 0.44, 0.46, 0.5))


# 浅色：浅灰白底 + 极淡点阵，玻璃变浅色磨砂。
func _draw_backdrop_light(size_rect: Rect2) -> void:
    _backdrop.draw_rect(size_rect, NIGHT)
    var step := 26.0
    var y := 13.0
    while y < size_rect.size.y:
        var x := 13.0
        while x < size_rect.size.x:
            _backdrop.draw_circle(Vector2(x, y), 1.0, Color(0, 0, 0, 0.05))
            x += step
        y += step


# 黄昏：紫橙渐变 + 夕阳微光 + 楼剪影。
func _draw_backdrop_dusk(size_rect: Rect2) -> void:
    var top := Color("#2B1B4D")
    var mid := Color("#8A4A7A")
    var low := Color("#E87A4A")
    var horizon := Color("#F4B860")
    var bands := 48
    for i in bands:
        var t := float(i) / float(bands - 1)
        var c: Color
        if t < 0.5:
            c = top.lerp(mid, t / 0.5)
        elif t < 0.8:
            c = mid.lerp(low, (t - 0.5) / 0.3)
        else:
            c = low.lerp(horizon, (t - 0.8) / 0.2)
        _backdrop.draw_rect(Rect2(0, size_rect.size.y * t, size_rect.size.x, size_rect.size.y / bands + 1.0), c)
    var sun := Vector2(size_rect.size.x * 0.72, size_rect.size.y * 0.60)
    _backdrop.draw_circle(sun, 150, Color(1.0, 0.72, 0.35, 0.18))
    _backdrop.draw_circle(sun, 70, Color(1.0, 0.80, 0.45, 0.25))
    var w := size_rect.size.x
    var h := size_rect.size.y
    for roof in [
        Rect2(w * 0.06, h * 0.70, w * 0.10, h * 0.30),
        Rect2(w * 0.20, h * 0.78, w * 0.08, h * 0.22),
        Rect2(w * 0.84, h * 0.66, w * 0.09, h * 0.34),
        Rect2(w * 0.68, h * 0.82, w * 0.11, h * 0.18),
    ]:
        _backdrop.draw_rect(roof, Color(0.10, 0.07, 0.16, 0.85))


# 真地图：整页铺一张模糊过的真实地图，玻璃浮在地图上；再压一层暗色保证字能看清。
func _draw_backdrop_realmap(size_rect: Rect2) -> void:
    if _realmap_tex != null:
        _backdrop.draw_texture_rect(_realmap_tex, size_rect, false)
    else:
        _backdrop.draw_rect(size_rect, NIGHT)
    _backdrop.draw_rect(size_rect, Color(0.04, 0.07, 0.09, 0.45))


# 深色极简：还是深色，只留很淡的网格，干净一点。
func _draw_backdrop_minimal(size_rect: Rect2) -> void:
    _backdrop.draw_rect(size_rect, NIGHT)
    var step := 52.0
    var x := 0.0
    while x < size_rect.size.x:
        _backdrop.draw_line(Vector2(x, 0), Vector2(x, size_rect.size.y), Color(1, 1, 1, 0.03))
        x += step
    var y := 0.0
    while y < size_rect.size.y:
        _backdrop.draw_line(Vector2(0, y), Vector2(size_rect.size.x, y), Color(1, 1, 1, 0.03))
        y += step


# 晴：明亮蓝天 + 阳光微光 + 几朵淡云；亮底，走浅色调色板。
func _draw_backdrop_sunny(size_rect: Rect2) -> void:
    var top := Color("#3E8FD0")
    var mid := Color("#7FB8E4")
    var low := Color("#BFE0F2")
    var horizon := Color("#EAF6FC")
    var bands := 48
    for i in bands:
        var t := float(i) / float(bands - 1)
        var c: Color
        if t < 0.5:
            c = top.lerp(mid, t / 0.5)
        elif t < 0.8:
            c = mid.lerp(low, (t - 0.5) / 0.3)
        else:
            c = low.lerp(horizon, (t - 0.8) / 0.2)
        _backdrop.draw_rect(Rect2(0, size_rect.size.y * t, size_rect.size.x, size_rect.size.y / bands + 1.0), c)
    # 阳光：右上微光。
    var sun := Vector2(size_rect.size.x * 0.82, size_rect.size.y * 0.14)
    _backdrop.draw_circle(sun, 170, Color(1.0, 0.98, 0.85, 0.35))
    _backdrop.draw_circle(sun, 80, Color(1.0, 0.99, 0.92, 0.5))
    _backdrop.draw_circle(sun, 34, Color(1.0, 1.0, 0.98, 0.8))
    # 几朵淡云。
    var w := size_rect.size.x
    var h := size_rect.size.y
    var cloud_pos := [
        Vector2(w * 0.18, h * 0.20),
        Vector2(w * 0.24, h * 0.23),
        Vector2(w * 0.55, h * 0.12),
        Vector2(w * 0.60, h * 0.15),
        Vector2(w * 0.38, h * 0.42),
    ]
    var cloud_r := [46.0, 34.0, 40.0, 28.0, 36.0]
    for i in cloud_pos.size():
        _backdrop.draw_circle(cloud_pos[i], cloud_r[i], Color(1, 1, 1, 0.55))
    # 淡楼块。
    for roof in [
        Rect2(w * 0.06, h * 0.70, w * 0.10, h * 0.30),
        Rect2(w * 0.20, h * 0.78, w * 0.08, h * 0.22),
        Rect2(w * 0.84, h * 0.66, w * 0.09, h * 0.34),
        Rect2(w * 0.68, h * 0.82, w * 0.11, h * 0.18),
    ]:
        _backdrop.draw_rect(roof, Color(0.45, 0.58, 0.68, 0.35))


# 雨：灰蓝调 + 顶部乌云 + 斜雨丝；暗底，不换调色板。
func _draw_backdrop_rainy(size_rect: Rect2) -> void:
    var top := Color("#2E3D47")
    var mid := Color("#46565F")
    var low := Color("#5A6B74")
    var bands := 48
    for i in bands:
        var t := float(i) / float(bands - 1)
        var c: Color
        if t < 0.5:
            c = top.lerp(mid, t / 0.5)
        else:
            c = mid.lerp(low, (t - 0.5) / 0.5)
        _backdrop.draw_rect(Rect2(0, size_rect.size.y * t, size_rect.size.x, size_rect.size.y / bands + 1.0), c)
    # 顶部乌云。
    var w := size_rect.size.x
    var h := size_rect.size.y
    var cloud_pos := [
        Vector2(w * 0.12, h * 0.07),
        Vector2(w * 0.20, h * 0.10),
        Vector2(w * 0.48, h * 0.05),
        Vector2(w * 0.56, h * 0.09),
        Vector2(w * 0.82, h * 0.06),
        Vector2(w * 0.90, h * 0.10),
    ]
    var cloud_r := [70.0, 56.0, 80.0, 62.0, 74.0, 58.0]
    for i in cloud_pos.size():
        _backdrop.draw_circle(cloud_pos[i], cloud_r[i], Color(0.16, 0.21, 0.26, 0.55))
    # 斜雨丝（固定种子，位置稳定）。
    var rng := RandomNumberGenerator.new()
    rng.seed = 1103
    for i in 90:
        var x := rng.randf_range(0.0, size_rect.size.x)
        var yy := rng.randf_range(0.0, size_rect.size.y)
        _backdrop.draw_line(Vector2(x, yy), Vector2(x - 6.0, yy + 20.0), Color(0.85, 0.92, 1.0, 0.20), 1.5)
    # 淡楼块（暗剪影）。
    for roof in [
        Rect2(w * 0.06, h * 0.70, w * 0.10, h * 0.30),
        Rect2(w * 0.20, h * 0.78, w * 0.08, h * 0.22),
        Rect2(w * 0.84, h * 0.66, w * 0.09, h * 0.34),
        Rect2(w * 0.68, h * 0.82, w * 0.11, h * 0.18),
    ]:
        _backdrop.draw_rect(roof, Color(0.10, 0.14, 0.17, 0.7))


# 阴：柔和灰白 + 大团淡云，没那么亮；亮底，走浅色调色板。
func _draw_backdrop_cloudy(size_rect: Rect2) -> void:
    var top := Color("#AEB8BE")
    var mid := Color("#C3CBD0")
    var low := Color("#DDE3E6")
    var bands := 48
    for i in bands:
        var t := float(i) / float(bands - 1)
        var c: Color
        if t < 0.5:
            c = top.lerp(mid, t / 0.5)
        else:
            c = mid.lerp(low, (t - 0.5) / 0.5)
        _backdrop.draw_rect(Rect2(0, size_rect.size.y * t, size_rect.size.x, size_rect.size.y / bands + 1.0), c)
    # 大团淡云：白 + 浅灰两层。
    var w := size_rect.size.x
    var h := size_rect.size.y
    var cloud_pos := [
        Vector2(w * 0.15, h * 0.16),
        Vector2(w * 0.42, h * 0.10),
        Vector2(w * 0.72, h * 0.18),
        Vector2(w * 0.30, h * 0.40),
        Vector2(w * 0.62, h * 0.44),
    ]
    var cloud_r := [72.0, 88.0, 78.0, 60.0, 66.0]
    for i in cloud_pos.size():
        _backdrop.draw_circle(cloud_pos[i], cloud_r[i], Color(1, 1, 1, 0.5))
        _backdrop.draw_circle(cloud_pos[i] + Vector2(12, 8), cloud_r[i] * 0.7, Color(0.72, 0.77, 0.80, 0.35))
    # 淡楼块。
    for roof in [
        Rect2(w * 0.06, h * 0.70, w * 0.10, h * 0.30),
        Rect2(w * 0.20, h * 0.78, w * 0.08, h * 0.22),
        Rect2(w * 0.84, h * 0.66, w * 0.09, h * 0.34),
        Rect2(w * 0.68, h * 0.82, w * 0.11, h * 0.18),
    ]:
        _backdrop.draw_rect(roof, Color(0.55, 0.62, 0.66, 0.35))


# 雪：冷白调 + 飘雪点；亮底，走浅色调色板。
func _draw_backdrop_snowy(size_rect: Rect2) -> void:
    var top := Color("#DCE8F0")
    var mid := Color("#EAF1F6")
    var low := Color("#F7FAFC")
    var bands := 48
    for i in bands:
        var t := float(i) / float(bands - 1)
        var c: Color
        if t < 0.5:
            c = top.lerp(mid, t / 0.5)
        else:
            c = mid.lerp(low, (t - 0.5) / 0.5)
        _backdrop.draw_rect(Rect2(0, size_rect.size.y * t, size_rect.size.x, size_rect.size.y / bands + 1.0), c)
    # 飘雪点（固定种子，位置稳定）。
    var rng := RandomNumberGenerator.new()
    rng.seed = 2204
    for i in 130:
        var p := Vector2(rng.randf_range(0.0, size_rect.size.x), rng.randf_range(0.0, size_rect.size.y))
        var r := rng.randf_range(1.5, 3.5)
        _backdrop.draw_circle(p, r, Color(1, 1, 1, rng.randf_range(0.5, 0.9)))
    # 淡楼块（冷灰）。
    var w := size_rect.size.x
    var h := size_rect.size.y
    for roof in [
        Rect2(w * 0.06, h * 0.70, w * 0.10, h * 0.30),
        Rect2(w * 0.20, h * 0.78, w * 0.08, h * 0.22),
        Rect2(w * 0.84, h * 0.66, w * 0.09, h * 0.34),
        Rect2(w * 0.68, h * 0.82, w * 0.11, h * 0.18),
    ]:
        _backdrop.draw_rect(roof, Color(0.62, 0.70, 0.76, 0.35))


# 地图预览：透明底手绘（玻璃面板在后供底色），点阵 + 街道 + 楼块 + 蓝线。
# 注意：这里不画底色和边框——底色由玻璃面板提供，画了就把玻璃盖住了。
func _draw_route_preview() -> void:
    var size_rect := Rect2(Vector2.ZERO, _illustration.size)
    if _classic_style:
        _illustration.draw_rect(size_rect, Color("#1a3039"))
        _illustration.draw_rect(size_rect.grow(-1), EDGE, false, 1)
    var scale_factor := minf(_illustration.size.x / 326.0, _illustration.size.y / 206.0)
    var shift := (_illustration.size - Vector2(326, 206) * scale_factor) * 0.5
    _illustration.draw_set_transform(shift, 0, Vector2.ONE * scale_factor)

    # A block of stylized streets with the same marker colors as the player.
    for x in range(14, 325, 14):
        for y in range(14, 204, 14):
            _illustration.draw_circle(Vector2(x, y), 1, Color("#2e4951"))
    var street := PackedVector2Array([
        Vector2(26, 154), Vector2(121, 154), Vector2(121, 75),
        Vector2(223, 75), Vector2(223, 40), Vector2(292, 40),
    ])
    _illustration.draw_polyline(street, Color("#4d6864"), 19)
    for roof in [
        Rect2(37, 62, 63, 54), Rect2(146, 105, 65, 57),
        Rect2(242, 80, 48, 52), Rect2(151, 30, 46, 27),
    ]:
        _illustration.draw_rect(Rect2(roof.position + Vector2(0, 6), roof.size), Color("#34484b"))
        _illustration.draw_rect(roof, Color("#506f74"))
        _illustration.draw_line(roof.position + Vector2(7, 7), roof.position + Vector2(roof.size.x - 7, 7),
            Color("#7d9690"), 2)
    _illustration.draw_polyline(street, GOLD if _classic_style else BLUE, 3)
    _illustration.draw_circle(street[0], 5, OLD_MINT if _classic_style else SKY)
    _illustration.draw_circle(street[-1], 6, GOLD if _classic_style else BLUE)
    _illustration.draw_circle(street[-1], 2, OLD_INK)
    _illustration.draw_set_transform(Vector2.ZERO)

func _list(minimum_height:float) -> ItemList:
    var l:=ItemList.new()
    l.custom_minimum_size.y=minimum_height
    l.add_theme_stylebox_override("panel",_field_style(FIELD_EDGE))
    l.add_theme_stylebox_override("selected",_surface(Color(0.04, 0.52, 1.00, 0.35),EDGE,4,Vector2(4,2)))
    l.add_theme_stylebox_override("selected_focus",_surface(Color(0.04, 0.52, 1.00, 0.35),BLUE,4,Vector2(4,2)))
    l.add_theme_stylebox_override("focus",_surface(Color.TRANSPARENT,EDGE,6,Vector2.ZERO))
    l.add_theme_color_override("font_color",WHITE)
    l.add_theme_color_override("font_selected_color",WHITE)
    l.add_theme_constant_override("line_separation",7)
    l.add_theme_font_size_override("font_size",15)
    return l

func _spacer() -> Control:
    var c:=Control.new()
    c.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    return c

# =====================================================================
#  玻璃件（启动器与当前回放界面的配色一致）
# =====================================================================

# 玻璃面板：PanelContainer（空 stylebox）+ 满幅 ColorRect（玻璃 shader）+ 内容。
# ColorRect 永远在内容下面、mouse_filter 关掉，不挡点击。
func _glass_panel(radius: float, tint: Color) -> PanelContainer:
    var panel := PanelContainer.new()
    if _classic_style:
        panel.add_theme_stylebox_override("panel", _surface(PANEL, EDGE, 11, Vector2.ZERO))
        return panel
    panel.add_theme_stylebox_override("panel", StyleBoxEmpty.new())
    var glass := ColorRect.new()
    glass.mouse_filter = Control.MOUSE_FILTER_IGNORE
    var mat := ShaderMaterial.new()
    mat.shader = GLASS_SHADER
    mat.set_shader_parameter("tint", tint)
    mat.set_shader_parameter("corner_radius", radius)
    mat.set_shader_parameter("screen_size", get_viewport().get_visible_rect().size)
    glass.material = mat
    panel.add_child(glass)
    # 注意：玻璃是容器（PanelContainer）的孩子，尺寸由容器定——不要再设
    # PRESET_FULL_RECT 锚点，那会和容器布局打架，玻璃会错位（上一轮实测会向右偏）。
    glass.resized.connect(_sync_glass_rect.bind(glass))
    _glass_rects.append(glass)
    _sync_glass_rect(glass)
    return panel


func _sync_glass_rect(glass: ColorRect) -> void:
    if is_instance_valid(glass) and is_instance_valid(glass.material):
        glass.material.set_shader_parameter("panel_size", glass.size)


func _refresh_glass_screen_size() -> void:
    var size := get_viewport().get_visible_rect().size
    for glass in _glass_rects:
        if is_instance_valid(glass) and is_instance_valid(glass.material):
            glass.material.set_shader_parameter("screen_size", size)


# 按压反馈（Apple：pointer-down 瞬间缩到 0.97，松开弹簧回弹；可打断——
# 先杀旧 tween，从当前 scale 接着播，不跳变）。
func _wire_press_feedback(button: Button) -> void:
    if "--reduce-motion" in OS.get_cmdline_user_args(): return
    button.resized.connect(func() -> void: button.pivot_offset = button.size * 0.5)
    button.button_down.connect(func() -> void: _press_down(button))
    button.button_up.connect(func() -> void: _press_up(button))


func _press_down(button: Button) -> void:
    _kill_press_tween(button)
    button.scale = Vector2(0.97, 0.97)


func _press_up(button: Button) -> void:
    _kill_press_tween(button)
    var tween := create_tween()
    _press_tweens[button.get_instance_id()] = tween
    tween.tween_property(button, "scale", Vector2.ONE, 0.35).set_trans(Tween.TRANS_SPRING).set_ease(Tween.EASE_OUT)


func _kill_press_tween(button: Button) -> void:
    var key := button.get_instance_id()
    if _press_tweens.has(key):
        var old: Tween = _press_tweens[key]
        if old and old.is_valid():
            old.kill()
        _press_tweens.erase(key)


# 小弹一下（视图切换时）：从当前值起播，不跳变。
func _pop(control: Control, from_scale: float = 0.99) -> void:
    if "--reduce-motion" in OS.get_cmdline_user_args(): return
    if not is_instance_valid(control) or control.size.x <= 0:
        return
    control.pivot_offset = control.size * 0.5
    if control.scale.x > 0.995:
        control.scale = Vector2(from_scale, from_scale)
    var tween := create_tween()
    tween.tween_property(control, "scale", Vector2.ONE, 0.35).set_trans(Tween.TRANS_SPRING).set_ease(Tween.EASE_OUT)


# 入场：标题区和表单卡片弹簧弹入（阻尼默认临界，无回弹）。
func _play_entrance() -> void:
    if _classic_style or "--reduce-motion" in OS.get_cmdline_user_args(): return
    if not is_instance_valid(_intro) or not is_instance_valid(_form):
        return
    if _intro.size.x <= 0 or _form.size.x <= 0:
        return
    for node in [_intro, _form]:
        node.pivot_offset = node.size * 0.5
        node.scale = Vector2(0.96, 0.96)
        node.modulate.a = 0.0
    var tween := create_tween().set_parallel(true)
    tween.tween_property(_intro, "modulate:a", 1.0, 0.25)
    tween.tween_property(_intro, "scale", Vector2.ONE, 0.45).set_trans(Tween.TRANS_SPRING).set_ease(Tween.EASE_OUT)
    tween.tween_property(_form, "modulate:a", 1.0, 0.25)
    tween.tween_property(_form, "scale", Vector2.ONE, 0.45).set_trans(Tween.TRANS_SPRING).set_ease(Tween.EASE_OUT)

func _build_review() -> void:
    var v:=VBoxContainer.new()
    review=v
    _form_views.add_child(v)
    v.add_theme_constant_override("separation",12)

    var header:=HBoxContainer.new()
    v.add_child(header)
    var review_title := _label("确认路线",30,WHITE)
    review_title.add_theme_constant_override("font_spacing", -1)
    header.add_child(review_title)
    header.add_child(_spacer())
    leave_review=_button("返回日记")
    leave_review.pressed.connect(_leave_review)
    header.add_child(leave_review)

    review_note=_label("",14,MUTED)
    review_note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    v.add_child(review_note)

    review_columns=BoxContainer.new()
    review_columns.vertical=_is_stacked()
    review_columns.add_theme_constant_override("separation",16)
    v.add_child(review_columns)

    var ordered:=VBoxContainer.new()
    ordered.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    ordered.size_flags_stretch_ratio=.94
    ordered.add_theme_constant_override("separation",8)
    review_columns.add_child(ordered)
    ordered.add_child(_label("经过顺序",16,WHITE))
    route_list=_list(174)
    route_list.size_flags_vertical=Control.SIZE_EXPAND_FILL
    route_list.item_selected.connect(func(_i:int): _review_buttons())
    ordered.add_child(route_list)

    var mode_row:=HBoxContainer.new()
    ordered.add_child(mode_row)
    mode_row.add_child(_label("选中站 → 下一站",14,MUTED))
    mode_picker=OptionButton.new()
    for title in LEG_LABELS: mode_picker.add_item(title)
    mode_picker.set_item_disabled(6,true)
    for state in ["normal","hover","pressed","disabled"]:
        mode_picker.add_theme_stylebox_override(state,_field_style(FIELD_EDGE))
    mode_picker.add_theme_color_override("font_color", WHITE)
    mode_picker.add_theme_color_override("font_hover_color", WHITE)
    mode_picker.add_theme_color_override("font_disabled_color", Color("#819295"))
    mode_picker.item_selected.connect(func(j:int):
        var k:=_selected(route_list)
        if k>=0 and k<places.size()-1 and j<6:
            places[k]["mode_to_next"]=LEG_KEYS[j]
            _refresh_route(k)
    )
    mode_row.add_child(mode_picker)
    var adjust:=HBoxContainer.new()
    adjust.add_theme_constant_override("separation",8)
    ordered.add_child(adjust)
    go_up=_button("上移")
    go_up.pressed.connect(func(): _move_place(-1))
    adjust.add_child(go_up)
    go_down=_button("下移")
    go_down.pressed.connect(func(): _move_place(1))
    adjust.add_child(go_down)
    remove_place=_button("删除")
    remove_place.pressed.connect(func():
        var i:=_selected(route_list)
        if i>=0:
            places.remove_at(i)
            _refresh_route(i)
    )
    adjust.add_child(remove_place)

    var lookup:=VBoxContainer.new()
    lookup.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    lookup.size_flags_stretch_ratio=1.06
    lookup.add_theme_constant_override("separation",8)
    review_columns.add_child(lookup)
    lookup.add_child(_label("搜索地点或路段",16,WHITE))
    var search_row:=HBoxContainer.new()
    search_row.add_theme_constant_override("separation",8)
    lookup.add_child(search_row)
    query_box=LineEdit.new()
    query_box.placeholder_text="例如：南京东路"
    query_box.max_length=60
    query_box.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    _style_line_edit(query_box)
    query_box.text_submitted.connect(func(_s:String): _ask_search())
    search_row.add_child(query_box)
    do_search=_button("搜索")
    do_search.pressed.connect(_ask_search)
    search_row.add_child(do_search)
    found_list=_list(127)
    found_list.size_flags_vertical=Control.SIZE_EXPAND_FILL
    found_list.item_selected.connect(func(_i:int): _review_buttons())
    found_list.item_activated.connect(func(_i:int): _take_candidate(false))
    lookup.add_child(found_list)

    var insert:=HBoxContainer.new()
    insert.add_theme_constant_override("separation",8)
    lookup.add_child(insert)
    add_place=_button("插入到选中站后")
    add_place.pressed.connect(func(): _take_candidate(false))
    insert.add_child(add_place)
    replace_place=_button("替换选中站")
    replace_place.pressed.connect(func(): _take_candidate(true))
    insert.add_child(replace_place)

    var footer:=HBoxContainer.new()
    footer.add_theme_constant_override("separation",10)
    v.add_child(footer)
    review_message=_label("",14,MUTED)
    review_message.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    review_message.text_overrun_behavior=TextServer.OVERRUN_TRIM_ELLIPSIS
    footer.add_child(review_message)
    pin_open=_button("地图选点")
    pin_open.pressed.connect(func():
        var k:=_selected(found_list)
        var j:=_selected(route_list)
        var focus:Dictionary=found[k] if k>=0 else (places[j] if j>=0 else {})
        pin_map_requested.emit(focus)
    )
    footer.add_child(pin_open)
    accept_route=_button("生成回放",true)
    accept_route.custom_minimum_size=Vector2(146,43)
    accept_route.pressed.connect(func(): review_approved.emit(places.duplicate(true)))
    footer.add_child(accept_route)
    review.hide()

func _switch_review(to_review:bool) -> void:
    if view_motion and view_motion.is_valid(): view_motion.kill()
    form_stage.visible=not to_review
    review.visible=to_review
    var target:=review if to_review else form_stage
    target.modulate.a=1.0
    if "--reduce-motion" in OS.get_cmdline_user_args(): return
    target.modulate.a=.85
    view_motion=create_tween().set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)
    view_motion.tween_property(target,"modulate:a",1.0,.14)
    _pop(target, 0.99)

func show_review(data:Dictionary) -> void:
    places=data.get("stops",[]).duplicate(true)
    found=[]
    found_list.clear()
    query_box.clear()
    var notes:Array=data.get("ambiguous",[])
    var nearest_query:=str(data.get("nearest_query",""))
    if not nearest_query.is_empty():
        review_note.text="「%s」的候选在右边。暂未比较步行距离，不会自动选最近的一家。"%nearest_query
    elif not notes.is_empty():
        review_note.text="同名地点未自动选用：%s。请搜索确认。" % "、".join(notes)
    elif bool(data.get("truncated",false)):
        review_note.text="地点过多，只列出前 10 个。可以删除或拆成几段日记。"
    elif not data.get("bundled_aliases",[]).is_empty():
        review_note.text="校名对应校区附近的公共道路点，不是校门或教学楼。请确认列表里的起终点。"
    elif bool(data.get("road_hint",false)):
        review_note.text="日记里的「沿某路」不会自动变成必经条件；可搜索道路，选择其中一个路段。"
    else:
        review_note.text="可搜索新地点、插入必经点或替换站点。"
    review_message.text=""
    _switch_review(true)
    _refresh_route(0 if not places.is_empty() else -1)
    if not nearest_query.is_empty():
        query_box.text=nearest_query
        show_found({"candidates":data.get("suggested",[])})
    if places.size()<2:
        review_status("至少确认两个地点。可从右侧搜索添加。",true)
        query_box.grab_focus()
    else:
        route_list.grab_focus()
    print("REVIEW_OPEN stops=",places.size())

func review_status(message:String,error:bool=false) -> void:
    review_message.text=message
    review_message.tooltip_text=message
    review_message.add_theme_color_override("font_color",ERROR if error else MUTED)

func show_found(data:Dictionary) -> void:
    found=data.get("candidates",[])
    found_list.clear()
    for i in range(found.size()):
        var x:Dictionary=found[i]
        var detail:=_kind_label(x)
        found_list.add_item("%s  ·  %s  ·  %.4f, %.4f"%[x.get("name",""),detail,float(x.get("lon",0)),float(x.get("lat",0))])
    if not found.is_empty():
        found_list.select(0)
        review_status("选中右侧结果，再插入或替换。")
    else:
        review_status("本地地图没有找到这个名字，试试较短的地名。",true)
    _review_buttons()

func _kind_label(place:Dictionary) -> String:
    if place.get("kind")=="road": return "路段"
    return {
        "bus_stop":"公交站","transport_station":"车站","residential":"住宅区",
        "shopping":"商场","commercial":"商业楼","shop":"商铺",
        "hospital":"医院","clinic":"诊所","school":"学校","university":"大学",
        "restaurant":"餐馆","cafe":"咖啡店","bank":"银行","pharmacy":"药店","user_pin":"地图选点"
    }.get(place.get("category",""),"地点")

func _review_buttons() -> void:
    if not is_instance_valid(accept_route): return
    var a:=_selected(route_list)
    var b:=_selected(found_list)
    go_up.disabled=busy or a<=0
    go_down.disabled=busy or a<0 or a>=places.size()-1
    remove_place.disabled=busy or a<0
    add_place.disabled=busy or b<0 or places.size()>=10
    replace_place.disabled=busy or b<0 or a<0
    do_search.disabled=busy
    pin_open.disabled=busy or places.size()>=10
    query_box.editable=not busy
    if is_instance_valid(mode_picker):
        mode_picker.disabled=busy or a<0 or a>=places.size()-1
        var current:=0 if a<0 or a>=places.size()-1 else LEG_KEYS.find(places[a].get("mode_to_next","walking"))
        mode_picker.select(maxi(0,current))
    accept_route.disabled=busy or places.size()<2
    leave_review.text="取消任务" if busy else "返回日记"

func _refresh_route(i:int) -> void:
    route_list.clear()
    for n in range(places.size()):
        var x:Dictionary=places[n]
        var kind:=_kind_label(x)
        var suffix:="   · 路段必经点" if x.get("kind")=="road" else ("   · "+kind if kind!="地点" else "")
        var v:=LEG_KEYS.find(x.get("mode_to_next","walking"))
        if n<places.size()-1 and v>=0:
            suffix="  → "+LEG_LABELS[v]
        route_list.add_item("%02d   %s%s"%[n+1,x.get("name",""),suffix])
    if not places.is_empty() and i>=0:
        route_list.select(clampi(i,0,places.size()-1))
    _review_buttons()

func _selected(list:ItemList) -> int:
    var rows:=list.get_selected_items()
    return int(rows[0]) if not rows.is_empty() else -1

func _move_place(delta:int) -> void:
    var from:=_selected(route_list)
    var to:=from+delta
    if busy or from<0 or to<0 or to>=places.size(): return
    var x:Dictionary=places[from]
    places.remove_at(from)
    places.insert(to,x)
    _refresh_route(to)

func _ask_search() -> void:
    var q:=query_box.text.strip_edges()
    if busy: return
    if q.is_empty():
        review_status("先输入要找的地点或道路。",true)
        query_box.grab_focus()
    else:
        search_requested.emit(q)

func _take_candidate(replace:bool) -> void:
    var i:=_selected(found_list)
    var target:=_selected(route_list)
    if busy or i<0: return
    if replace and target>=0:
        places[target]=found[i]
    elif places.size()<10:
        target=target+1 if target>=0 else places.size()
        places.insert(target,found[i])
    else:
        return
    _refresh_route(target)
    review_status("已更新路线。")

func _build_pin_view() -> void:
    pin_view=VBoxContainer.new()
    pin_view.add_theme_constant_override("separation",10)
    _form_views.add_child(pin_view)
    var header:=HBoxContainer.new()
    pin_view.add_child(header)
    var pin_title := _label("地图选点",30,WHITE)
    pin_title.add_theme_constant_override("font_spacing", -1)
    header.add_child(pin_title)
    header.add_child(_spacer())
    var back:=_button("返回路线")
    header.add_child(back)
    back.pressed.connect(_close_pin_view)
    pin_help=_label("点门口附近的道路。滚轮缩放，放大后可拖动。",14,MUTED)
    pin_view.add_child(pin_help)
    # 选点画布自己画地图底色，玻璃只露一圈边框——画布放进玻璃框里，留 8px 边。
    var pin_frame := _glass_panel(14.0, GLASS_TINT)
    pin_view.add_child(pin_frame)
    var pin_margins := MarginContainer.new()
    pin_margins.add_theme_constant_override("margin_left", 8)
    pin_margins.add_theme_constant_override("margin_right", 8)
    pin_margins.add_theme_constant_override("margin_top", 8)
    pin_margins.add_theme_constant_override("margin_bottom", 8)
    pin_frame.add_child(pin_margins)
    pin_canvas=PinPicker.new()
    pin_canvas.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    pin_margins.add_child(pin_canvas)
    pin_canvas.picked.connect(func(lon:float,lat:float):
        pin_point={"lon":lon,"lat":lat}
        pin_help.text="已选点。取个名字，然后加入路线。"
        _pin_ready()
    )
    var meter:=HBoxContainer.new()
    meter.add_theme_constant_override("separation",8)
    pin_view.add_child(meter)
    var plus:=_button("＋")
    plus.pressed.connect(func(): pin_canvas.center_zoom(1.35))
    var minus:=_button("－")
    minus.pressed.connect(func(): pin_canvas.center_zoom(1.0/1.35))
    meter.add_child(plus)
    meter.add_child(minus)
    pin_name=LineEdit.new()
    pin_name.placeholder_text="地点名称（如：小区东门）"
    pin_name.max_length=36
    _style_line_edit(pin_name)
    pin_name.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    pin_name.text_changed.connect(func(_s:String): _pin_ready())
    meter.add_child(pin_name)
    pin_keep=CheckBox.new()
    pin_keep.text="保存为常用"
    pin_keep.tooltip_text="只保存在本机，下次可以输入这个名字。"
    pin_keep.add_theme_color_override("font_color", WHITE)
    meter.add_child(pin_keep)
    pin_confirm=_button("加入路线",true)
    pin_confirm.disabled=true
    pin_confirm.pressed.connect(func():
        if pin_confirm.disabled: return
        var point:=pin_point.duplicate()
        point["name"]=pin_name.text.strip_edges()
        point["kind"]="pin"
        point["category"]="user_pin"
        point["osm"]="%d%06d" % [int(Time.get_unix_time_from_system()), randi()%1000000]
        pin_added.emit(point,pin_keep.button_pressed)
    )
    meter.add_child(pin_confirm)
    pin_view.hide()

func _pin_ready() -> void:
    pin_confirm.disabled=pin_point.is_empty() or pin_name.text.strip_edges().length()<2

func show_pin_map(data:Dictionary) -> void:
    if not pin_canvas.load_map(data):
        review_status("无法显示这张离线地图。",true)
        return
    pin_point={}
    pin_name.clear()
    pin_keep.button_pressed=false
    pin_help.text="点门口附近的道路。滚轮缩放，放大后可拖动。"
    if not str(data.get("building_release","")).is_empty():
        pin_help.text+="   OSM · Overture"
    _pin_ready()
    review.hide()
    pin_view.show()

func _close_pin_view() -> void:
    pin_view.hide()
    _switch_review(true)

func add_pin_to_route(point:Dictionary) -> void:
    if places.size()>=10:
        _close_pin_view()
        review_status("最多 10 个地点，请先删除一个。",true)
        return
    var i:=_selected(route_list)
    var match_index:=places.find_custom(func(old): return old is Dictionary and old.get("kind")=="pin" and old.get("name")==point["name"])
    if match_index>=0:
        i=match_index
        places[i]=point
    else:
        i=i+1 if i>=0 else places.size()
        places.insert(i,point)
    _close_pin_view()
    _refresh_route(i)

func _leave_review() -> void:
    if busy:
        cancel_requested.emit()
        return
    _switch_review(false)
    diary.grab_focus()

func _build_history() -> void:
    history_view=VBoxContainer.new()
    history_view.add_theme_constant_override("separation",12)
    _form_views.add_child(history_view)
    history_view.hide()
    var header:=HBoxContainer.new()
    history_view.add_child(header)
    var history_title := _label("历史存档",30,WHITE)
    history_title.add_theme_constant_override("font_spacing", -1)
    header.add_child(history_title)
    header.add_child(_spacer())
    var close:=_button("返回日记")
    close.pressed.connect(_close_history)
    header.add_child(close)
    history_view.add_child(_label("成功生成的回放会留在本机。打开旧存档，不用重新算路线。",15,MUTED))
    history_list=_list(210)
    history_list.item_selected.connect(func(_i:int):
        history_play.disabled=false
        history_delete.disabled=false)
    history_list.item_activated.connect(func(_i:int): _play_history())
    history_view.add_child(history_list)
    var bottom:=HBoxContainer.new()
    bottom.add_theme_constant_override("separation",12)
    history_view.add_child(bottom)
    history_status=_label("",14,MUTED)
    history_status.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    history_status.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    bottom.add_child(history_status)
    history_play=_button("播放存档",true)
    history_play.pressed.connect(_play_history)
    bottom.add_child(history_play)
    history_delete=_button("删除回放")
    history_delete.disabled=true
    history_delete.pressed.connect(_confirm_delete_history)
    bottom.add_child(history_delete)

func show_history(result: Dictionary) -> void:
    history_entries=result.get("entries",[])
    history_list.clear()
    for entry in history_entries:
        history_list.add_item("%s  ·  %s  ·  %s" % [entry["date"], entry["city"], entry["route"]])
        history_list.set_item_tooltip(history_list.item_count-1,"%s · %s · %.0f 秒" % [entry["city"],entry["route"],entry["duration"]])
    var msg:="还没有可播放的存档。" if history_entries.is_empty() else "本机存档：%d 条。双击也可播放。" % history_entries.size()
    if result.get("limited",false): msg+=" 仅列出近期存档。"
    var damaged:=int(result.get("damaged",0))
    if damaged>0: msg+=" 有 %d 条存档缺失或损坏，已跳过。" % damaged
    set_history_status(msg)
    form_stage.hide()
    history_view.show()
    history_play.disabled=history_entries.is_empty()
    history_delete.disabled=history_entries.is_empty()
    if not history_entries.is_empty():
        history_list.select(0)
        history_list.grab_focus()

func set_history_status(message: String,error:bool=false) -> void:
    history_status.text=message
    history_status.add_theme_color_override("font_color",ERROR if error else MUTED)

func _play_history() -> void:
    var i:=_selected(history_list)
    if i>=0 and i<history_entries.size():
        history_replay_requested.emit(history_entries[i]["id"])

func _confirm_delete_history() -> void:
    if busy: return
    var i:=_selected(history_list)
    if i<0 or i>=history_entries.size(): return
    var entry:Dictionary=history_entries[i]
    _confirm_remove("删除回放","将「%s」的这条回放移入本机归档？已下载地图不会被删除。" % entry["route"],
        func(): history_delete_requested.emit(str(entry["id"])))


func _close_history() -> void:
    history_view.hide()
    form_stage.show()
    history_button.grab_focus()


var _local_places: Array = []
var _visible_local_places: Array = []
var _local_places_city := ""
var _local_search_region := ""
var _local_places_panel: VBoxContainer
var _local_places_details: VBoxContainer
var _local_toggle: Button
var _local_place_list: ItemList
var _local_map_button: Button
var _local_map_popup: AcceptDialog
var _local_map_canvas: Control
var _local_map_caption: Label
var _local_filter: LineEdit
var _local_places_state: Label
var _local_pick_state: Label
var _local_origin: Dictionary
var _local_end: Dictionary
var _local_generated := ""
var _place_pick_buttons: Array[Button] = []

func _build_local_places(body: VBoxContainer) -> void:
    _local_places_panel=VBoxContainer.new()
    _local_places_panel.add_theme_constant_override("separation",6)
    body.add_child(_local_places_panel)
    var bar:=HBoxContainer.new()
    _local_places_panel.add_child(bar)
    var toggle:=_button("附近常用地点")
    toggle.toggle_mode=true
    _local_toggle=toggle
    bar.add_child(toggle)
    _local_places_state=_label("",13,MUTED)
    _local_places_state.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    _local_places_state.clip_text=true
    bar.add_child(_local_places_state)
    _local_places_details=VBoxContainer.new()
    _local_places_details.add_theme_constant_override("separation",5)
    _local_places_panel.add_child(_local_places_details)
    _local_places_details.hide()
    toggle.toggled.connect(func(enabled:bool): _local_places_details.visible=enabled)
    _local_filter=LineEdit.new()
    _style_line_edit(_local_filter)
    _local_filter.placeholder_text="在本机地图里找地点"
    _local_filter.max_length=50
    _local_filter.text_changed.connect(func(_text:String): _refresh_local_places())
    _local_places_details.add_child(_local_filter)
    _local_place_list=_list(105)
    _local_places_details.add_child(_local_place_list)
    var controls:=HBoxContainer.new()
    controls.add_theme_constant_override("separation",6)
    _local_places_details.add_child(controls)
    _local_map_button=_button("在地图上预览")
    _local_map_button.tooltip_text="查看离线地图；选中地点后会标在地图上。"
    _local_map_button.pressed.connect(_ask_local_map)
    controls.add_child(_local_map_button)
    _local_place_list.item_activated.connect(func(_i:int): _ask_local_map())
    for role in ["起点","终点"]:
        var choose:=_button("设为"+role)
        choose.pressed.connect(func():
            var i:=_selected(_local_place_list)
            if i>=0 and i<_visible_local_places.size():
                _choose_local_stop(role,_visible_local_places[i]))
        choose.disabled=true
        _place_pick_buttons.append(choose)
        controls.add_child(choose)
    _local_place_list.item_selected.connect(func(_i:int):
        for choose in _place_pick_buttons: choose.disabled=busy)
    _local_pick_state=_label("",13,MUTED)
    _local_pick_state.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    _local_pick_state.clip_text=true
    controls.add_child(_local_pick_state)
    _local_places_panel.hide()

func _update_local_context(label:String) -> void:
    if not is_instance_valid(_local_places_panel): return
    if label.is_empty():
        _local_places_panel.hide()
        return
    # Only map packs are small enough to present as a useful nearby list.
    if not _no_presets and label in ["上海","杭州","济宁"]:
        _local_places_panel.hide()
        return
    _local_places_panel.show()
    if label==_local_places_city and not _local_places.is_empty(): return
    _local_places_city=label
    _local_search_region=""
    _local_places.clear()
    _local_origin={}
    _local_end={}
    _local_generated=""
    _local_pick_state.text=""
    _local_filter.clear()
    _refresh_local_places()
    _local_places_state.text="读取本机地图地点…"
    call_deferred("_request_local_context",label)

func _request_local_context(label:String) -> void:
    if not busy and _city_value(city.selected)==label and not label.is_empty():
        local_places_requested.emit(label)

func show_local_places(label:String,result:Array,bounded:bool,region:String="") -> void:
    if label!=_city_value(city.selected) or label!=_local_places_city: return
    _local_places=result
    _local_search_region=region
    if not result.is_empty(): _local_toggle.button_pressed=true
    _local_places_state.text="边界内 / 附近 · %d 项" % result.size() if bounded else "地图范围内 · %d 项" % result.size()
    if result.is_empty(): _local_places_state.text="本机地图没有可推荐的命名地点。"
    _refresh_local_places()

func _route_fragment() -> String:
    var text:String=diary.text.strip_edges()
    if text.is_empty() or text.ends_with("。") or text.ends_with("？") or text.length()>120:
        return ""
    var tail:=text
    for prefix in ["步行到","走到","骑车到","到","经过","从","去","，","。","\n"]:
        if tail.contains(prefix): tail=tail.get_slice(prefix,tail.count(prefix))
    tail=tail.strip_edges()
    # The nearby-list helper is for unfinished place names, not diary activities.
    var meal_note:=RegEx.create_from_string("^(?:(?:随后|然后|接着|后来|我|还|又)\\s*)*(?:吃了|喝了|尝了)")
    if meal_note.search(tail)!=null: return ""
    return tail if tail.length() in range(1,31) else ""

func _search_compact(value:String) -> String:
    var clean:=value.to_lower().strip_edges()
    for sep in [" ","　","，",",","·","-"]:
        clean=clean.replace(sep,"")
    return clean

func _local_search_keyword(value:String) -> String:
    var query:=_search_compact(value)
    var region:=_search_compact(_local_search_region)
    for prefix in [region,region.trim_suffix("市")]:
        if prefix.length()>=2 and query.begins_with(prefix) and query.length()>prefix.length():
            return query.substr(prefix.length())
    return query

func _refresh_local_places() -> void:
    if not is_instance_valid(_local_place_list): return
    _local_place_list.clear()
    _visible_local_places.clear()
    var typed:=_local_filter.text.strip_edges().to_lower()
    var q:=_local_search_keyword(typed if not typed.is_empty() else _route_fragment())
    var category_names: Dictionary={"restaurant":"餐饮","library":"图书馆","square":"广场","university":"校园","school":"学校","college":"学校","residential":"居住区","bus_stop":"公交站","transport_station":"车站","park":"公园","shopping":"购物","shop":"商店"}
    var inside:=0
    var nearby:=0
    var rows:=_local_places
    if not q.is_empty():
        var literal:=_search_compact(typed if not typed.is_empty() else _route_fragment())
        rows=_local_places.filter(func(row):
            var title:=_search_compact(str(row.get("name","")))
            return title.contains(literal) or title.contains(q))
        # Keep the exact spelling (e.g. 青岛大学) ahead of the results found
        # after removing a redundant administrative prefix.
        rows.sort_custom(func(a,b):
            var x:=_search_compact(str(a.get("name","")))
            var y:=_search_compact(str(b.get("name","")))
            var rx:=0 if x==literal else 1 if x==q else 2 if x.begins_with(q) else 3
            var ry:=0 if y==literal else 1 if y==q else 2 if y.begins_with(q) else 3
            return rx<ry or (rx==ry and int(a.get("distance",0))<int(b.get("distance",0))))
    for row in rows:
        var title:=str(row.get("name",""))
        if title.is_empty(): continue
        var outside:bool=row.get("scope")=="附近"
        if q.is_empty() and (nearby>=6 if outside else inside>=8): continue
        if outside: nearby+=1
        else: inside+=1
        _visible_local_places.append(row)
        var kind:=str(row.get("category_label",""))
        if kind.is_empty(): kind=category_names.get(row.get("category",""),"地点")
        var scope:=str(row.get("scope","区域内"))
        _local_place_list.add_item("%s · %s · %s" % [title,kind,"范围内" if scope=="区域内" else scope])
        if _visible_local_places.size()>=20: break
    for choose in _place_pick_buttons: choose.disabled=true
    if _visible_local_places.is_empty() and not q.is_empty():
        _local_place_list.add_item("未找到对应地名")
        _local_place_list.set_item_selectable(0,false)

func _ask_local_map() -> void:
    var area:=_city_value(city.selected)
    if busy or area.is_empty(): return
    var i:=_selected(_local_place_list)
    var focus: Dictionary=_visible_local_places[i] if i>=0 and i<_visible_local_places.size() else {}
    local_map_requested.emit(area,focus)

func _build_local_map_popup() -> void:
    _local_map_popup=AcceptDialog.new()
    _local_map_popup.title="本机地图预览"
    _local_map_popup.ok_button_text="关闭"
    _local_map_popup.min_size=Vector2i(640,465)
    add_child(_local_map_popup)
    var box:=VBoxContainer.new()
    box.add_theme_constant_override("separation",8)
    _local_map_popup.add_child(box)
    _local_map_caption=_label("",16,WHITE)
    _local_map_caption.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    box.add_child(_local_map_caption)
    _local_map_canvas=PinPicker.new()
    _local_map_canvas.size_flags_vertical=Control.SIZE_EXPAND_FILL
    _local_map_canvas.custom_minimum_size=Vector2(0,350)
    box.add_child(_local_map_canvas)
    var bar:=HBoxContainer.new()
    box.add_child(bar)
    var more:=_button("＋")
    more.pressed.connect(func(): _local_map_canvas.center_zoom(1.35))
    bar.add_child(more)
    var less:=_button("－")
    less.pressed.connect(func(): _local_map_canvas.center_zoom(1.0/1.35))
    bar.add_child(less)
    var credit:=_label("滚轮缩放，拖动看周边。© OpenStreetMap contributors",13,MUTED)
    bar.add_child(credit)

func show_local_map(data:Dictionary) -> void:
    if not is_instance_valid(_local_map_popup): _build_local_map_popup()
    if not _local_map_canvas.load_map(data):
        show_status("无法显示这张本机地图。",true)
        return
    var focus: Dictionary=data.get("focus",{})
    _local_map_caption.text=str(focus.get("name","")) if not focus.is_empty() else "当前下载的地图范围"
    var layers: Array[String]=[]
    if not str(data.get("building_release","")).is_empty(): layers.append("建筑")
    if bool(data.get("overture_ocean",false)): layers.append("海面")
    if not layers.is_empty(): _local_map_caption.text+=" · "+"、".join(layers)+" © Overture Maps Foundation"
    show_status("")
    _local_map_popup.popup_centered(Vector2i(751,543))
    if not focus.is_empty():
        _local_map_canvas.call_deferred("center_on",float(focus["lon"]),float(focus["lat"]))


func _choose_local_stop(role:String,row:Dictionary) -> void:
    if busy or row.is_empty(): return
    if role in ["起点","start"]: _local_origin=row.duplicate(true)
    elif role in ["终点","end"]: _local_end=row.duplicate(true)
    else: return
    _local_pick_state.text="%s → %s" % [_local_origin.get("name","未选起点"),_local_end.get("name","未选终点")]
    if _local_origin.is_empty() or _local_end.is_empty(): return
    if _local_origin.get("osm")==_local_end.get("osm") and _local_origin.get("kind")==_local_end.get("kind"):
        _local_pick_state.text="请选择两个不同地点。"
        return
    _local_generated="从%s步行到%s。" % [_local_origin["name"],_local_end["name"]]
    diary.text=_local_generated
    _sync_submit()

func preselected_local_route() -> Array:
    if not _local_generated.is_empty() and diary.text.strip_edges().begins_with(_local_generated) and not _local_origin.is_empty() and not _local_end.is_empty():
        return [_local_origin,_local_end]
    return []


var _region_search_query: LineEdit
var _region_scope_field: LineEdit
var _region_search_button: Button
var _region_candidate_list: ItemList
var _region_use_button: Button
var _region_preview_link: Button
var _region_range_bar: HBoxContainer
var _range_popup: AcceptDialog
var _range_canvas: Control
var _range_status: Label
var _range_coordinates: Label
var _range_radius_control: SpinBox
var _region_selection: Label
var _region_manual: VBoxContainer
var _region_candidates: Array = []
var _region_focus: Dictionary = {}

func _build_place_search(parent: VBoxContainer) -> void:
    var search:=HBoxContainer.new()
    search.add_theme_constant_override("separation",8)
    parent.add_child(search)
    search.add_child(_label("地区",14,MUTED))
    _region_scope_field=LineEdit.new()
    _style_line_edit(_region_scope_field)
    _region_scope_field.max_length=32
    _region_scope_field.custom_minimum_size.x=120
    _region_scope_field.placeholder_text="城市或区"
    _region_scope_field.tooltip_text="默认优先当前地图附近；输入城市或区名缩小范围，填「全国」取消。也可以在关键词前写城市，例如「青岛 万象城」。"
    _region_scope_field.text_submitted.connect(func(_q:String): _submit_region_search())
    _region_scope_field.text_changed.connect(func(_q:String): _reset_region_query())
    search.add_child(_region_scope_field)
    _region_search_query=LineEdit.new()
    _style_line_edit(_region_search_query)
    _region_search_query.max_length=80
    _region_search_query.placeholder_text="关键词，例如 万象 或 青岛 万象城"
    _region_search_query.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    _region_search_query.text_submitted.connect(func(_q:String): _submit_region_search())
    _region_search_query.text_changed.connect(func(_q:String): _reset_region_query())
    search.add_child(_region_search_query)
    _region_search_button=_button("搜索",true)
    _region_search_button.pressed.connect(_submit_region_search)
    search.add_child(_region_search_button)
    _region_candidate_list=_list(123)
    _region_candidate_list.item_selected.connect(func(i:int):
        _region_use_button.disabled=busy
        _region_preview_link.visible=true
        if not _region_candidates[i].is_empty():
            var row: Dictionary=_region_candidates[i]
            _region_selection.text="候选位置：%s · %s" % [row.get("name",""),row.get("district","")])
    _region_candidate_list.item_activated.connect(_use_region_candidate)
    _region_candidate_list.hide()
    parent.add_child(_region_candidate_list)
    var choose_row:=HBoxContainer.new()
    choose_row.add_theme_constant_override("separation",8)
    parent.add_child(choose_row)
    _region_use_button=_button("选中此地区")
    _region_use_button.hide()
    _region_use_button.pressed.connect(func(): _use_region_candidate(_selected(_region_candidate_list)))
    choose_row.add_child(_region_use_button)
    _region_preview_link=_button("预览候选范围")
    _region_preview_link.tooltip_text="查看候选地点的附近半径和实际下载边界"
    _region_preview_link.hide()
    _region_preview_link.pressed.connect(func():
        var i:=_selected(_region_candidate_list)
        if i>=0 and i<_region_candidates.size():
            if _region_focus.is_empty() or _region_candidates[i].get("osm_id")!=_region_focus.get("osm_id") or _region_candidates[i].get("osm_type")!=_region_focus.get("osm_type"):
                _use_region_candidate(i)
            _open_range_preview())
    choose_row.add_child(_region_preview_link)
    _region_selection=_label("",14,MUTED)
    _region_selection.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    parent.add_child(_region_selection)

func _reset_region_query() -> void:
    if not _region_focus.is_empty():
        _regions_name.clear()
        _regions_lon.clear()
        _regions_lat.clear()
    _region_focus={}
    _region_candidates.clear()
    _region_candidate_list.clear()
    _region_candidate_list.hide()
    _region_use_button.hide()
    _region_preview_link.hide()
    _region_selection.text=""
    _sync_region_range()
    _set_region_download_disabled(not _region_manual.visible)

func _selected_map_center() -> Array:
    var idx:=city.selected-_region_offset()
    if idx<0 or idx>=_region_options.size(): return []
    var bounds:Variant=_region_options[idx].get("bbox")
    if not bounds is Array or bounds.size()!=4: return []
    return [(float(bounds[0])+float(bounds[2]))/2.0,(float(bounds[1])+float(bounds[3]))/2.0]

func _submit_region_search() -> void:
    if busy: return
    var query:=_region_search_query.text.strip_edges()
    if query.length()<2:
        region_job_message("请输入至少两个字的地点名。",true)
        return
    _region_focus={}
    _region_candidates.clear()
    _region_candidate_list.clear()
    _region_candidate_list.hide()
    _region_use_button.hide()
    _region_preview_link.hide()
    _region_selection.text=""
    _regions_name.clear()
    _regions_lon.clear()
    _regions_lat.clear()
    _sync_region_range()
    _set_region_download_disabled(true)
    var scope:=_region_scope_field.text.strip_edges()
    if scope.is_empty(): scope=_local_search_region
    region_search_requested.emit(query,scope,_selected_map_center())

func show_region_candidates(result:Array,cached:bool,scope:String="") -> void:
    _region_candidates=result
    _region_candidate_list.clear()
    for row in result:
        var kind:=str(row.get("type_label",""))
        var label:="%s%s　·　%s" % [row.get("name",""),("〔"+kind+"〕") if not kind.is_empty() else "",row.get("district","")]
        _region_candidate_list.add_item(label)
        _region_candidate_list.set_item_tooltip(_region_candidate_list.item_count-1,label)
    _region_candidate_list.visible=not result.is_empty()
    _region_use_button.visible=not result.is_empty()
    _region_use_button.disabled=true
    _region_preview_link.hide()
    if result.is_empty():
        region_job_message("没找到。可以加上城市或区名再查，也可手填坐标。",true)
        return
    var prefix:="已用本机搜索缓存。" if cached else ""
    if not scope.is_empty(): prefix+="地区：%s。 " % scope
    region_job_message(prefix+"请先选中正确的地区，再下载地图。")

func _use_region_candidate(i:int) -> void:
    if busy or i<0 or i>=_region_candidates.size(): return
    var row:Dictionary=_region_candidates[i]
    _region_candidate_list.select(i)
    _region_focus={"osm_type":row.get("osm_type",""),"osm_id":row.get("osm_id",""),"search_region":row.get("search_region","")}
    _regions_name.text=str(row["area_name"])
    _regions_lon.text=str(row["lon"])
    _regions_lat.text=str(row["lat"])
    _regions_radius.value=float(row["radius"])
    _regions_radius.get_line_edit().text="%.1f" % _regions_radius.value
    _sync_region_range()
    _set_region_download_disabled(false)
    _region_selection.text="已选 %s · %s" % [row.get("name",""),row.get("district","")]
    var detail:="按选中地点的地图边界自动定范围。" if row.get("extent")!=null else "地点没有边界，使用 1 公里。"
    if row.get("limited",false): detail="地区较大，本次只下载中心附近；可搜索更小片区。"
    region_job_message("下载半径 %.1f 公里。%s" % [float(row["radius"]),detail])


var _regions_popup: ConfirmationDialog
var _region_download_button: Button
var _regions_name: LineEdit
var _regions_lon: LineEdit
var _regions_lat: LineEdit
var _regions_radius: SpinBox
var _regions_status: Label
const REGION_PRESETS := [
    ["南京夫子庙",118.78815,32.01768],
    ["北京王府井",116.41175,39.91445],
    ["青岛栈桥",120.31595,36.06004],
    ["成都宽窄巷子",104.0544,30.6647],
    ["济宁万达周边",116.5997,35.4087]]
func _build_region_downloader() -> void:
    _regions_popup=ConfirmationDialog.new()
    _regions_popup.title="下载地区地图"
    _regions_popup.min_size=Vector2i(650,510)
    _regions_popup.get_ok_button().hide()
    _regions_popup.get_cancel_button().hide()
    _regions_popup.dialog_close_on_escape=false
    _regions_popup.dialog_hide_on_ok=false
    _regions_popup.confirmed.connect(_submit_region_download)
    add_child(_regions_popup)
    var shell:=VBoxContainer.new()
    shell.custom_minimum_size=Vector2(618,470)
    shell.add_theme_constant_override("separation",10)
    _regions_popup.add_child(shell)
    var scroll:=ScrollContainer.new()
    scroll.size_flags_vertical=Control.SIZE_EXPAND_FILL
    scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    shell.add_child(scroll)
    var v:=VBoxContainer.new()
    v.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    v.add_theme_constant_override("separation",8)
    scroll.add_child(v)
    var heading:=HBoxContainer.new()
    v.add_child(heading)
    var intro:=_label("先搜索并确认地区，再下载地图。",16,WHITE)
    intro.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    heading.add_child(intro)
    var back:=_button("返回")
    back.pressed.connect(func():
        if busy: cancel_requested.emit()
        _regions_popup.hide())
    heading.add_child(back)
    var privacy:=_label("联网时只发搜索词和地图范围，不发日记。地图下载包含 OpenStreetMap 和 Overture 建筑；卫星地表来自 ESA。",13,MUTED)
    privacy.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    v.add_child(privacy)
    _build_place_search(v)
    _region_range_bar=HBoxContainer.new()
    _region_range_bar.add_theme_constant_override("separation",8)
    _region_range_bar.add_child(_label("附近范围（公里）",15,WHITE))
    _regions_radius=_radius_input()
    _regions_radius.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    _regions_radius.value_changed.connect(func(value:float):
        _regions_radius.get_line_edit().text="%.1f" % value
        _sync_range_dialog())
    _region_range_bar.add_child(_regions_radius)
    var range_preview_button:=_button("预览范围")
    range_preview_button.pressed.connect(_open_range_preview)
    _region_range_bar.add_child(range_preview_button)
    v.add_child(_region_range_bar)
    _region_range_bar.hide()
    var advanced:=_button("高级选项 · 手填坐标")
    advanced.toggle_mode=true
    v.add_child(advanced)
    _region_manual=VBoxContainer.new()
    v.add_child(_region_manual)
    _region_manual.hide()
    advanced.toggled.connect(func(enabled:bool):
        _region_manual.visible=enabled
        _sync_region_range()
        if not busy: _set_region_download_disabled(not enabled and _region_focus.is_empty()))
    if not _no_presets:
        var quick:=OptionButton.new()
        quick.add_item("选择公开景点示例 / 自填坐标")
        for vinfo in REGION_PRESETS: quick.add_item(vinfo[0])
        quick.item_selected.connect(func(i:int):
            if i>0:
                _region_focus={}
                _regions_name.text=REGION_PRESETS[i-1][0]
                _regions_lon.text=str(REGION_PRESETS[i-1][1])
                _regions_lat.text=str(REGION_PRESETS[i-1][2])
                _sync_region_range())
        _region_manual.add_child(quick)
    _regions_name=LineEdit.new()
    _regions_name.placeholder_text="给这片地图起个名字" if _no_presets else "本地名称，例如 南京夫子庙"
    _regions_name.max_length=22
    _region_manual.add_child(_regions_name)
    var coords:=HBoxContainer.new()
    _region_manual.add_child(coords)
    _regions_lon=LineEdit.new()
    _regions_lon.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    _regions_lon.placeholder_text="WGS84 经度"
    coords.add_child(_regions_lon)
    _regions_lat=LineEdit.new()
    _regions_lat.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    _regions_lat.placeholder_text="WGS84 纬度"
    coords.add_child(_regions_lat)
    _regions_lon.text_changed.connect(func(_value:String): _sync_region_range())
    _regions_lat.text_changed.connect(func(_value:String): _sync_region_range())
    var source:=_label("数据：© OpenStreetMap contributors / ODbL · Overture Maps Foundation。",13,MUTED)
    source.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    v.add_child(source)
    _regions_status=_label("",14,MUTED)
    _regions_status.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    v.add_child(_regions_status)
    var footer:=HBoxContainer.new()
    footer.alignment=BoxContainer.ALIGNMENT_END
    shell.add_child(footer)
    _region_download_button=_button("下载并保存",true)
    _region_download_button.pressed.connect(_submit_region_download)
    footer.add_child(_region_download_button)
    _set_region_download_disabled(true)
    _regions_popup.canceled.connect(func():
        if busy: cancel_requested.emit())

func _radius_input() -> SpinBox:
    var field:=SpinBox.new()
    field.min_value=.6
    field.max_value=2
    field.step=.1
    field.value=1
    return field


func _range_center() -> Variant:
    var x:=_regions_lon.text.strip_edges()
    var y:=_regions_lat.text.strip_edges()
    if not x.is_valid_float() or not y.is_valid_float(): return null
    if not (73.0<=x.to_float() and x.to_float()<=135.1 and 17.5<=y.to_float() and y.to_float()<=54.0): return null
    # Array keeps double-precision values until the visual projection.
    return [x.to_float(),y.to_float()]


func _sync_region_range() -> void:
    if is_instance_valid(_region_range_bar):
        _region_range_bar.visible=_range_center()!=null or _region_manual.visible
    _sync_range_dialog()


func _sync_range_dialog() -> void:
    if not is_instance_valid(_range_popup) or not _range_popup.visible: return
    var c: Variant=_range_center()
    if c==null:
        _range_popup.hide()
        return
    _range_radius_control.set_value_no_signal(_regions_radius.value)
    _range_radius_control.get_line_edit().text="%.1f" % _regions_radius.value
    _range_coordinates.text="中心 %.6f°, %.6f°    ·    半径 %.1f 公里" % [c[0],c[1],_regions_radius.value]
    _range_canvas.set_range(c[0],c[1],_regions_radius.value)


func _open_range_preview() -> void:
    if busy: return
    var c: Variant=_range_center()
    if c==null:
        region_job_message("请先搜索并选中地区，或手填有效经纬度。",true)
        return
    _regions_radius.apply()
    if not is_instance_valid(_range_popup):
        _range_popup=AcceptDialog.new()
        _range_popup.title="预览下载范围"
        _range_popup.min_size=Vector2i(590,452)
        _range_popup.ok_button_text="返回地图下载"
        _regions_popup.add_child(_range_popup)
        var content:=VBoxContainer.new()
        content.add_theme_constant_override("separation",6)
        _range_popup.add_child(content)
        var top:=HBoxContainer.new()
        content.add_child(top)
        _range_coordinates=_label("",14,WHITE)
        _range_coordinates.size_flags_horizontal=Control.SIZE_EXPAND_FILL
        top.add_child(_range_coordinates)
        _range_radius_control=_radius_input()
        _range_radius_control.value_changed.connect(func(value:float): _regions_radius.value=value)
        top.add_child(_range_radius_control)
        var legend:=HBoxContainer.new()
        content.add_child(legend)
        legend.add_child(_label("●  青色圆：附近半径",13,Color("#57eadd")))
        legend.add_child(_label("□  黄色框：实际下载范围（含四角）",13,Color("#ffd997")))
        _range_canvas=preload("res://scripts/download_range_preview.gd").new()
        _range_canvas.size_flags_vertical=Control.SIZE_EXPAND_FILL
        content.add_child(_range_canvas)
        var footer:=HBoxContainer.new()
        content.add_child(footer)
        _range_status=_label("",13,MUTED)
        _range_status.size_flags_horizontal=Control.SIZE_EXPAND_FILL
        footer.add_child(_range_status)
        var attribution:=LinkButton.new()
        attribution.text="OpenStreetMap 版权与许可 ↗"
        attribution.pressed.connect(func(): OS.shell_open("https://www.openstreetmap.org/copyright"))
        footer.add_child(attribution)
        _range_canvas.status_changed.connect(func(note:String): _range_status.text=note)
        _range_popup.visibility_changed.connect(func(): _range_canvas.set_active(_range_popup.visible))
    _range_status.text="正在加载预览底图…"
    _range_popup.popup_centered(Vector2i(620,462))
    _sync_range_dialog()


func _open_region_downloader() -> void:
    if busy:return
    _regions_status.text=""
    if _region_scope_field.text.is_empty():
        _region_scope_field.placeholder_text=_local_search_region if not _local_search_region.is_empty() else "城市或区"
    _set_region_download_disabled(_region_focus.is_empty() and not _region_manual.visible)
    _regions_popup.popup_centered(Vector2i(650,515))
    _region_search_query.grab_focus()

func _submit_region_download() -> void:
    var x:=_regions_lon.text.strip_edges()
    var y:=_regions_lat.text.strip_edges()
    if busy:return
    if not x.is_valid_float() or not y.is_valid_float() or _regions_name.text.strip_edges().length()<2:
        region_job_message("请填地区名和有效的 WGS84 经度、纬度。",true)
        return
    _regions_radius.apply()
    _set_region_download_disabled(true)
    regional_download_requested.emit({"area_name":_regions_name.text,"lon":x.to_float(),"lat":y.to_float(),"radius":_regions_radius.value,"prefer_direct_osm":_no_presets,"place_focus":_region_focus})

func _set_region_download_disabled(disabled:bool) -> void:
    _region_download_button.disabled=disabled
    _regions_popup.get_ok_button().disabled=disabled

func region_job_message(message:String,error:bool=false) -> void:
    if not is_instance_valid(_regions_status): return
    _regions_status.text=message
    _regions_status.add_theme_color_override("font_color",ERROR if error else MUTED)
    if error:_set_region_download_disabled(_region_focus.is_empty() and not _region_manual.visible)

func install_region_result(entry:Dictionary,cached:bool,landcover:String="osm") -> void:
    _regions_popup.hide()
    _reset_region_options()
    for i in range(_region_offset(),city.item_count):
        if _city_value(i)==entry.get("city"):
            city.select(i)
            _switch_city(i)
            break
    var counts:Dictionary=entry.get("stats",{})
    var surface_note:="卫星地表已缓存" if landcover=="worldcover" else "地表仅用 OSM 标注"
    if entry.has("overture_release"):
        surface_note+=" · Overture 已核对，新增 %d 个轮廓" % int(entry.get("overture_buildings",0))
    if entry.get("elevation_status")=="ready": surface_note+=" · 海拔已缓存"
    elif entry.get("elevation_status")=="unavailable": surface_note+=" · 海拔未取到，暂用平面"
    if int(entry.get("ocean_areas",0))>0: surface_note+=" · 海面已缓存"
    elif entry.get("ocean_status")=="unavailable": surface_note+=" · 海面数据未取到，可重新下载"
    show_status(("%s · 已可离线用 · %.2f MB 路网和地物 · %d 条道路 / %d 个建筑要素 · %s" % [
        "已复用缓存" if cached else "地图下载完成",float(entry.get("bytes",0))/1048576.0,
        int(counts.get("roads",0)),int(counts.get("buildings",0)),surface_note]))
