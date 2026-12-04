extends ConfirmationDialog
## User selects an existing local map and a verified point on each side.
signal lookup_requested(side:String, area:String, query:String)
signal bake_requested(parameters:Dictionary)

const MODE_KEYS := ["generic","bus","subway","train","hsr","airplane"]
const MODE_LABELS := ["通用","公交","地铁","火车","高铁","飞机"]
var _sides: Dictionary = {}
var _status: Label
var _note: Label
var _style_font: Font
var _mode: OptionButton
var _duration: float
var _busy := false

func _ready() -> void:
    title="跨地区回放"
    dialog_hide_on_ok=false
    ok_button_text="确认略过途中并生成"
    cancel_button_text="返回"
    min_size=Vector2i(690,435)
    _style_font=SystemFont.new()
    _style_font.font_names=PackedStringArray(["Microsoft YaHei UI","Noto Sans CJK SC","Segoe UI"])
    var dialog_theme:=Theme.new()
    dialog_theme.default_font=_style_font
    dialog_theme.default_font_size=17
    theme=dialog_theme
    var body:=VBoxContainer.new()
    body.add_theme_constant_override("separation",12)
    add_child(body)
    body.add_child(_label("分别选两张已下载地图，再选定各自的地点。",17))
    var cols:=HBoxContainer.new()
    cols.add_theme_constant_override("separation",18)
    body.add_child(cols)
    _build_side(cols,"origin","起点")
    _build_side(cols,"destination","终点")
    var modes:=HBoxContainer.new()
    body.add_child(modes)
    modes.add_child(_label("过场动画（仅画面）",16))
    _mode=OptionButton.new()
    for caption in MODE_LABELS: _mode.add_item(caption)
    modes.add_child(_mode)
    _note=_label("只回放两端，中间用黑屏 Loading 跳过；不计算跨区路线，不核验实际交通。",16)
    _note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    _note.custom_minimum_size.x=630
    body.add_child(_note)
    _status=_label("",16)
    _status.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    _status.custom_minimum_size.x=630
    body.add_child(_status)
    confirmed.connect(_confirm)
    _sync()

func _label(caption:String, font_size:int) -> Label:
    var result:=Label.new()
    result.text=caption
    result.add_theme_font_size_override("font_size",font_size)
    return result

func _build_side(cols:HBoxContainer, key:String, caption:String) -> void:
    var box:=VBoxContainer.new()
    box.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    cols.add_child(box)
    box.add_child(_label(caption,19))
    var map_option:=OptionButton.new()
    map_option.custom_minimum_size.x=310
    map_option.fit_to_longest_item=false
    box.add_child(map_option)
    var row:=HBoxContainer.new()
    box.add_child(row)
    var field:=LineEdit.new()
    field.placeholder_text="在这张地图里搜地点"
    field.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    field.max_length=60
    row.add_child(field)
    var run:=Button.new()
    run.text="搜索"
    row.add_child(run)
    var list:=ItemList.new()
    list.custom_minimum_size.y=137
    list.text_overrun_behavior=TextServer.OVERRUN_TRIM_ELLIPSIS
    box.add_child(list)
    _sides[key]={"area":map_option,"query":field,"button":run,"list":list,"rows":[]}
    map_option.item_selected.connect(func(_value:int): _reset_side(key))
    field.text_changed.connect(func(_value:String): _reset_side(key))
    field.text_submitted.connect(func(_value:String): _lookup(key))
    run.pressed.connect(func(): _lookup(key))
    list.item_selected.connect(func(_value:int): _sync())

func start(areas:Array, active:String, seconds:float, draft:String) -> void:
    _duration=seconds
    _busy=false
    _mode.select(0)
    for key in _sides:
        var side:Dictionary=_sides[key]
        var option:OptionButton=side["area"]
        option.clear()
        option.add_item("选择已下载地图")
        option.set_item_metadata(0,"")
        option.select(0)
        for area in areas:
            option.add_item(str(area))
            var i:=option.item_count-1
            option.set_item_metadata(i,area)
            if key=="origin" and area==active: option.select(i)
        side["query"].clear()
        _reset_side(key)
    # A simple two-place diary may seed both search fields, never confirm them.
    var regex:=RegEx.create_from_string("^从([^。；，、\\n]{2,40}?)(?:乘公交|坐公交|坐地铁|坐高铁|坐火车|坐飞机|骑车|步行|开车)?到([^。；，、\\n]{2,40})[。！？]?$")
    var hit:=regex.search(draft.strip_edges())
    if hit:
        _sides["origin"]["query"].text=hit.get_string(1)
        _sides["destination"]["query"].text=hit.get_string(2)
    status_message("" if areas.size()>=2 else "需要先下载两张不同的地区地图。",areas.size()<2)
    popup_centered(Vector2i(710,454))
    _sync()

func _area(side:Dictionary) -> String:
    var option: OptionButton=side["area"]
    return str(option.get_selected_metadata())

func _reset_side(key:String) -> void:
    var side:Dictionary=_sides[key]
    side["list"].clear()
    side["rows"]=[]
    _sync()

func _lookup(key:String) -> void:
    var side:Dictionary=_sides[key]
    if _busy or side["button"].disabled: return
    _reset_side(key)
    set_working(true)
    lookup_requested.emit(key,_area(side),side["query"].text.strip_edges())

func found(key:String,area:String,query:String,rows:Array) -> void:
    if not _sides.has(key): return
    var side:Dictionary=_sides[key]
    if not visible or _area(side)!=area or side["query"].text.strip_edges()!=query: return
    side["rows"]=rows
    for row in rows:
        side["list"].add_item("%s · %s" % [str(row.get("name","")),str(row.get("category_label","地点"))])
    status_message("请点击对应的地点，确认是你要的校区或地标。" if not rows.is_empty() else "这个地点不在该地图的索引中。可换简称，或检查是否下载了正确的片区。",rows.is_empty())

func set_working(value:bool) -> void:
    _busy=value
    _sync()

func status_message(message:String,error:bool=false) -> void:
    _status.text=message
    _status.add_theme_color_override("font_color",Color("#ffb9a6") if error else Color("#e0ecea"))

func _selected(side:Dictionary) -> Dictionary:
    var list:ItemList=side["list"]
    var indices:=list.get_selected_items()
    if indices.is_empty() or indices[0]>=side["rows"].size(): return {}
    return side["rows"][indices[0]]

func _sync() -> void:
    if _sides.size()!=2: return
    for key in _sides:
        var side:Dictionary=_sides[key]
        side["area"].disabled=_busy
        side["query"].editable=not _busy
        side["list"].mouse_filter=Control.MOUSE_FILTER_IGNORE if _busy else Control.MOUSE_FILTER_STOP
        side["button"].disabled=_busy or _area(side).is_empty() or side["query"].text.strip_edges().length()<2
    if not is_instance_valid(_mode): return
    _mode.disabled=_busy
    var a:Dictionary=_sides["origin"]
    var b:Dictionary=_sides["destination"]
    var same:=not _area(a).is_empty() and _area(a)==_area(b)
    _note.text="两端选了同一张地图，请用普通路线回放。" if same else "只回放两端，中间用黑屏 Loading 跳过；不计算跨区路线，不核验实际交通。"
    get_ok_button().disabled=_busy or same or _selected(a).is_empty() or _selected(b).is_empty()
    get_cancel_button().disabled=_busy

func _confirm() -> void:
    if get_ok_button().disabled: return
    var a:Dictionary=_sides["origin"]
    var b:Dictionary=_sides["destination"]
    set_working(true)
    bake_requested.emit({"origin":{"area":_area(a),"place":_selected(a)},
        "destination":{"area":_area(b),"place":_selected(b)},
        "duration":_duration,"skip_confirmed":true,"visual_mode":MODE_KEYS[_mode.selected]})
