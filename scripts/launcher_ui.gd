extends Control
const LEG_KEYS := ["walking","bicycling","driving","bus","subway","train","choose"]
const LEG_LABELS := ["步行","骑车","开车","公交","地铁","火车","请选择"]
var mode_picker: OptionButton
signal run_requested(diary: String, duration: float, city: String)
signal cancel_requested
signal history_requested
signal history_replay_requested(job: String)
signal search_requested(query: String)
signal review_approved(places: Array)
signal regional_download_requested(details: Dictionary)
signal pin_map_requested(focus: Dictionary)
signal pin_added(point: Dictionary, remember: bool)
const OLD_INK := Color("#13232c")
const NIGHT := Color("#101c23")
const PANEL := Color("#172a33")
const FIELD := Color("#14242d")
const EDGE := Color("#36515b")
const WHITE := Color("#f2eee2")
const MUTED := Color("#adc0c1")
const OLD_MINT := Color("#97debd")
const GOLD := Color("#f4d17d")
const ERROR := Color("#ffad9e")
const SHANGHAI := "下午先去豫园逛了逛，接着走到外滩看黄浦江，最后沿南京东路步行街走到了人民广场。"
const JINING := "从济宁测试点步行到济宁太白路万达广场。"
const HANGZHOU := "下午先去雷峰塔，沿西湖边走到柳浪闻莺歇了一会儿，最后逛了钱王祠。"
var diary: TextEdit
var city: OptionButton
var status: Label
var history_view: VBoxContainer
var history_button: Button
var history_list: ItemList
var history_status: Label
var history_play: Button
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
const PinPicker=preload("res://scripts/pin_picker.gd")
var pin_view: VBoxContainer
var pin_canvas: Control
var pin_name: LineEdit
var pin_keep: CheckBox
var pin_confirm: Button
var pin_help: Label
var pin_open: Button
var pin_point: Dictionary = {}

func _ready() -> void:
    set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    var app_theme := Theme.new()
    app_theme.default_font_size = 16
    app_theme.set_color("font_color", "Label", WHITE)
    theme = app_theme

    var background := ColorRect.new()
    background.color = NIGHT
    background.mouse_filter = Control.MOUSE_FILTER_IGNORE
    add_child(background)
    background.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)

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
    if "--jining-demo" in OS.get_cmdline_user_args():
        city.select(2)
        _switch_city(2)
    _build_review()
    _build_pin_view()
    _build_history()
    set_busy(false)


func _build_intro() -> void:
    _intro = VBoxContainer.new()
    _intro.size_flags_vertical = Control.SIZE_SHRINK_CENTER
    _intro.add_theme_constant_override("separation", 14)
    _layout.add_child(_intro)
    _intro.add_child(_label("Life Log RPG", 46, WHITE))
    var subtitle := _label("把真实路线和生活日记变成像素回放。", 17, MUTED)
    subtitle.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _intro.add_child(subtitle)

    _illustration = Control.new()
    _illustration.custom_minimum_size.y = 206
    _illustration.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _illustration.draw.connect(_draw_route_preview)
    _illustration.resized.connect(_illustration.queue_redraw)
    _intro.add_child(_illustration)

func _build_form() -> void:
    _form = PanelContainer.new()
    _form.add_theme_stylebox_override("panel", _surface(PANEL, EDGE, 11, Vector2(28, 25)))
    _form.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _layout.add_child(_form)

    _form_views=VBoxContainer.new()
    _form.add_child(_form_views)
    var body := VBoxContainer.new()
    form_stage=body
    body.add_theme_constant_override("separation", 14)
    _form_views.add_child(body)
    _build_region_downloader()
    var top_row:=HBoxContainer.new()
    body.add_child(top_row)
    top_row.add_child(_label("生成回放",30,WHITE))
    top_row.add_child(_spacer())
    history_button=_button("历史存档")
    history_button.pressed.connect(func(): history_requested.emit())
    top_row.add_child(history_button)
    var map_download_button:=_button("下载地图")
    map_download_button.pressed.connect(_open_region_downloader)
    top_row.add_child(map_download_button)
    hint=_label("输入日记，识别地点并确认路线。无需 Key。",15,MUTED)
    hint.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    body.add_child(hint)

    diary=_text_area("例如：下午先去豫园，后来走到外滩。")
    diary.custom_minimum_size.y=116
    diary.text_changed.connect(_sync_submit)
    body.add_child(diary)

    var actions:=HBoxContainer.new()
    actions.add_theme_constant_override("separation",12)
    body.add_child(actions)
    actions.add_child(_label("所在城市",15,WHITE))
    city=OptionButton.new()
    city.add_item("上海")
    city.add_item("杭州西湖")
    city.add_item("济宁任城 · 测试区")
    _add_region_options(city)
    city.custom_minimum_size=Vector2(161,38)
    for state in ["normal","hover","pressed","disabled"]:
        city.add_theme_stylebox_override(state,_surface(FIELD,EDGE,6,Vector2(10,5)))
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
    var spacer:=Control.new()
    spacer.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    actions.add_child(spacer)
    example_button=_button("填入上海示例")
    example_button.pressed.connect(func():
        diary.text=previous_example
        _sync_submit()
    )
    actions.add_child(example_button)

    button=_button("识别地点",true)
    button.custom_minimum_size.y=48
    button.pressed.connect(_submit)
    body.add_child(button)

    spin=ProgressBar.new()
    spin.custom_minimum_size.y=4
    spin.show_percentage=false
    spin.indeterminate=true
    spin.add_theme_stylebox_override("background",_surface(FIELD,FIELD,2,Vector2.ZERO))
    spin.add_theme_stylebox_override("fill",_surface(OLD_MINT,OLD_MINT,2,Vector2.ZERO))
    body.add_child(spin)
    status=_label("",15,MUTED)
    status.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    status.hide()
    body.add_child(status)
    cancel=_button("取消")
    cancel.pressed.connect(func(): cancel_requested.emit())
    body.add_child(cancel)

var _region_options: Array[Dictionary] = []

func _add_region_options(menu: OptionButton) -> void:
    var rt:=OS.get_executable_path().get_base_dir().path_join("runtime")
    if OS.has_feature("editor") or OS.get_name()=="Linux":
        var override_dir:=OS.get_environment("LIFELOG_DEMO_RUNTIME")
        rt=override_dir if not override_dir.is_empty() else ProjectSettings.globalize_path("res://")
    var data_dir:=rt.path_join("data")
    var used:=["上海","杭州","济宁"]
    _read_region_options(menu,data_dir,used)
    _read_region_options(menu,"user://map-packs",used)

func _read_region_options(menu:OptionButton,data_dir:String,used:Array) -> void:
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
        _region_options.append(entry)
        menu.add_item(str(entry.get("title",key)).substr(0,40))
        if _region_options.size()>=100: break

func _city_value(i:int) -> String:
    if i<3: return ["上海","杭州","济宁"][maxi(i,0)]
    return str(_region_options[i-3]["city"])

func _switch_city(i:int) -> void:
    var old_example:=previous_example
    if i<3:
        previous_example=[SHANGHAI,HANGZHOU,JINING][i]
        example_button.text=["填入上海示例","填入西湖示例","填入济宁步行示例"][i]
        hint.text=["输入日记，识别地点并确认路线。无需 Key。","杭州仅覆盖西湖区域。输入日记后可确认路线，无需 Key。","济宁仅覆盖任城试验区域。地点以离线地图的标注为准。"][i]
    else:
        previous_example=str(_region_options[i-3].get("example","")).substr(0,600)
        if previous_example.is_empty() and _city_value(i)=="南京夫子庙":
            previous_example="从南京夫子庙步行到江南贡院。"
        example_button.text="填入地区示例"
        hint.text="使用已安装的地区地图包，识别地点和回放不需要 Key。"
    example_button.disabled=previous_example.is_empty()
    if diary.text==old_example:
        diary.text=previous_example
    _sync_submit()

func _sync_submit() -> void:
    if is_instance_valid(button):
        button.disabled=busy or diary.text.strip_edges().is_empty() or diary.text.length()>600

func _submit() -> void:
    if busy or review.visible or pin_view.visible or history_view.visible: return
    var text:=diary.text.strip_edges()
    if text.is_empty() or text.length()>600:
        show_status("请输入一段 600 字以内的日记。",true)
        return
    duration.apply()
    run_requested.emit(text,duration.value,_city_value(city.selected))

func set_busy(b:bool) -> void:
    busy=b
    diary.editable=not b
    city.disabled=b
    duration.editable=not b
    example_button.disabled=b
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

func _resize_layout() -> void:
    var stacked := size.x < 855
    _layout.vertical = stacked
    _layout.custom_minimum_size.x = maxf(0, minf(size.x - 60, 1080))
    _layout.add_theme_constant_override("separation", 23 if stacked else 42)
    _intro.custom_minimum_size.x = 0 if stacked else 326
    _illustration.visible = not stacked
    if is_instance_valid(review_columns): review_columns.vertical=stacked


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


func _button(value: String, primary: bool = false) -> Button:
    var node := Button.new()
    node.text = value
    node.custom_minimum_size.y = 39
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
    return node


func _text_area(placeholder: String) -> TextEdit:
    var node := TextEdit.new()
    node.placeholder_text = placeholder
    node.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
    node.custom_minimum_size.y = 99
    node.add_theme_stylebox_override("normal", _surface(FIELD, EDGE, 6, Vector2(11, 9)))
    node.add_theme_stylebox_override("read_only", _surface(FIELD, EDGE, 6, Vector2(11, 9)))
    node.add_theme_color_override("font_color", WHITE)
    node.add_theme_color_override("font_placeholder_color", MUTED)
    return node


func _style_line_edit(node: LineEdit) -> void:
    node.add_theme_stylebox_override("normal", _surface(FIELD, EDGE, 6, Vector2(10, 6)))
    node.add_theme_stylebox_override("read_only", _surface(FIELD, EDGE, 6, Vector2(10, 6)))
    node.add_theme_color_override("font_color", WHITE)


func _draw_route_preview() -> void:
    var size_rect := Rect2(Vector2.ZERO, _illustration.size)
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
    _illustration.draw_polyline(street, GOLD, 3)
    _illustration.draw_circle(street[0], 5, OLD_MINT)
    _illustration.draw_circle(street[-1], 6, GOLD)
    _illustration.draw_circle(street[-1], 2, OLD_INK)
    _illustration.draw_set_transform(Vector2.ZERO)
func _list(minimum_height:float) -> ItemList:
    var l:=ItemList.new()
    l.custom_minimum_size.y=minimum_height
    l.add_theme_stylebox_override("panel",_surface(FIELD,EDGE,6,Vector2(8,6)))
    l.add_theme_stylebox_override("selected",_surface(Color("#31534d"),EDGE,4,Vector2(4,2)))
    l.add_theme_stylebox_override("selected_focus",_surface(Color("#31534d"),OLD_MINT,4,Vector2(4,2)))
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

func _build_review() -> void:
    var v:=VBoxContainer.new()
    review=v
    _form_views.add_child(v)
    v.add_theme_constant_override("separation",12)

    var header:=HBoxContainer.new()
    v.add_child(header)
    header.add_child(_label("确认路线",30,WHITE))
    header.add_child(_spacer())
    leave_review=_button("返回日记")
    leave_review.pressed.connect(_leave_review)
    header.add_child(leave_review)

    review_note=_label("",14,MUTED)
    review_note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    v.add_child(review_note)

    review_columns=BoxContainer.new()
    review_columns.vertical=size.x<855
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
    header.add_child(_label("地图选点",30,WHITE))
    header.add_child(_spacer())
    var back:=_button("返回路线")
    header.add_child(back)
    back.pressed.connect(_close_pin_view)
    pin_help=_label("点门口附近的道路。滚轮缩放，放大后可拖动。",14,MUTED)
    pin_view.add_child(pin_help)
    pin_canvas=PinPicker.new()
    pin_view.add_child(pin_canvas)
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
    header.add_child(_label("历史存档",30,WHITE))
    header.add_child(_spacer())
    var close:=_button("返回日记")
    close.pressed.connect(_close_history)
    header.add_child(close)
    history_view.add_child(_label("成功生成的回放会留在本机。打开旧存档，不用重新算路线。",15,MUTED))
    history_list=_list(210)
    history_list.item_selected.connect(func(_i:int): history_play.disabled=false)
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

func _close_history() -> void:
    history_view.hide()
    form_stage.show()
    history_button.grab_focus()


var _regions_popup: ConfirmationDialog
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
    _regions_popup.title="下载地区地图 · 0 Key"
    _regions_popup.min_size=Vector2i(540,365)
    _regions_popup.get_ok_button().text="下载并保存"
    _regions_popup.get_cancel_button().text="返回"
    _regions_popup.dialog_close_on_escape=false
    _regions_popup.dialog_hide_on_ok=false
    _regions_popup.confirmed.connect(_submit_region_download)
    add_child(_regions_popup)
    var v:=VBoxContainer.new()
    v.add_theme_constant_override("separation",10)
    _regions_popup.add_child(v)
    var intro:=_label("先下载附近的路网和地图数据，再用 Tinyworlds 画图。",16,WHITE)
    intro.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    v.add_child(intro)
    var privacy:=_label("首次联网只请求所选坐标范围，不上传日记。下载后可离线回放。",14,MUTED)
    privacy.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    v.add_child(privacy)
    var quick:=OptionButton.new()
    quick.add_item("选择公开景点示例 / 自填坐标")
    for vinfo in REGION_PRESETS: quick.add_item(vinfo[0])
    quick.item_selected.connect(func(i:int):
        if i>0:
            _regions_name.text=REGION_PRESETS[i-1][0]
            _regions_lon.text=str(REGION_PRESETS[i-1][1])
            _regions_lat.text=str(REGION_PRESETS[i-1][2]))
    v.add_child(quick)
    _regions_name=LineEdit.new()
    _regions_name.placeholder_text="本地名称，例如 南京夫子庙"
    _regions_name.max_length=22
    v.add_child(_regions_name)
    var coords:=HBoxContainer.new()
    v.add_child(coords)
    _regions_lon=LineEdit.new()
    _regions_lon.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    _regions_lon.placeholder_text="WGS84 经度"
    coords.add_child(_regions_lon)
    _regions_lat=LineEdit.new()
    _regions_lat.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    _regions_lat.placeholder_text="WGS84 纬度"
    coords.add_child(_regions_lat)
    var r:=HBoxContainer.new()
    r.add_child(_label("下载半径（公里）",15,WHITE))
    _regions_radius=SpinBox.new()
    _regions_radius.min_value=.6
    _regions_radius.max_value=2
    _regions_radius.step=.1
    _regions_radius.value=1
    r.add_child(_regions_radius)
    v.add_child(r)
    var source:=_label("数据：© OpenStreetMap contributors / ODbL，按当前地图标注。",13,MUTED)
    source.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    v.add_child(source)
    _regions_status=_label("",14,MUTED)
    _regions_status.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    v.add_child(_regions_status)
    _regions_popup.canceled.connect(func():
        if busy: cancel_requested.emit())

func _open_region_downloader() -> void:
    if busy:return
    _regions_status.text=""
    _regions_popup.get_ok_button().disabled=false
    _regions_popup.popup_centered(Vector2i(560,374))

func _submit_region_download() -> void:
    var x:=_regions_lon.text.strip_edges()
    var y:=_regions_lat.text.strip_edges()
    if busy:return
    if not x.is_valid_float() or not y.is_valid_float() or _regions_name.text.strip_edges().length()<2:
        region_job_message("请填地区名和有效的 WGS84 经度、纬度。",true)
        return
    _regions_radius.apply()
    _regions_popup.get_ok_button().disabled=true
    regional_download_requested.emit({"area_name":_regions_name.text,"lon":x.to_float(),"lat":y.to_float(),"radius":_regions_radius.value})

func region_job_message(message:String,error:bool) -> void:
    if not is_instance_valid(_regions_status): return
    _regions_status.text=message
    _regions_status.add_theme_color_override("font_color",ERROR if error else MUTED)
    if error:_regions_popup.get_ok_button().disabled=false

func install_region_result(entry:Dictionary,cached:bool) -> void:
    _regions_popup.hide()
    while city.item_count>3:city.remove_item(city.item_count-1)
    _region_options.clear()
    _add_region_options(city)
    for i in range(3,city.item_count):
        if _city_value(i)==entry.get("city"):
            city.select(i)
            _switch_city(i)
            break
    var counts:Dictionary=entry.get("stats",{})
    show_status(("%s · 已可离线用 · %.2f MB · %d 条道路 / %d 个建筑要素" % [
        "已复用缓存" if cached else "地图下载完成",float(entry.get("bytes",0))/1048576.0,
        int(counts.get("roads",0)),int(counts.get("buildings",0))]))
