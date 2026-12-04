extends ConfirmationDialog
## Ordered checkpoints selected from any number of downloaded maps.
signal lookup_requested(side:String, area:String, query:String)
signal bake_requested(parameters:Dictionary)
signal pin_map_requested(area:String, focus:Dictionary)

const PinPicker := preload("res://scripts/pin_picker.gd")

const MODE_KEYS := ["generic","bus","subway","train","hsr","airplane"]
const MODE_LABELS := ["通用","公交","地铁","火车","高铁","飞机"]
const MAX_STOPS := 10
var _checkpoints: Array[Dictionary]=[]
var _rows: Array=[]
var _queue: ItemList
var _pick: ItemList
var _area_pick: OptionButton
var _query: LineEdit
var _search_button: Button
var _add_button: Button
var _up: Button
var _down: Button
var _delete: Button
var _status: Label
var _map_button: Button
var _pin_popup: AcceptDialog
var _pin_canvas: Control
var _pin_caption: Label
var _pin_name: LineEdit
var _pin_area := ""
var _pin_request_area := ""
var _pin := {}
var _last_pin_id := 0
var _note: Label
var _mode: OptionButton
var _duration: float
var _busy := false

func _ready() -> void:
    title="跨地区回放"
    dialog_hide_on_ok=false
    ok_button_text="生成回放"
    cancel_button_text="返回"
    min_size=Vector2i(680,435)
    var style_font:=SystemFont.new()
    style_font.font_names=PackedStringArray(["Microsoft YaHei UI","Noto Sans CJK SC","Segoe UI"])
    var dialog_theme:=Theme.new()
    dialog_theme.default_font=style_font
    dialog_theme.default_font_size=17
    theme=dialog_theme
    var body:=VBoxContainer.new()
    body.add_theme_constant_override("separation",12)
    add_child(body)
    _note=_label("按顺序添加地点",17)
    body.add_child(_note)
    var cols:=HBoxContainer.new()
    cols.add_theme_constant_override("separation",19)
    body.add_child(cols)
    var left:=_column(cols,"回放顺序")
    var right:=_column(cols,"查找地点")
    _queue=_list(left,216)
    _queue.name="CrossOrder"
    _queue.item_selected.connect(func(_idx:int): _sync())
    var order:=HBoxContainer.new()
    left.add_child(order)
    _up=_button(order,"上移",func(): _move(-1))
    _down=_button(order,"下移",func(): _move(1))
    _delete=_button(order,"删除",_remove)
    _area_pick=OptionButton.new()
    _area_pick.fit_to_longest_item=false
    _area_pick.custom_minimum_size.x=315
    right.add_child(_area_pick)
    _area_pick.item_selected.connect(func(_idx:int): _clear_candidates())
    var query_row:=HBoxContainer.new()
    right.add_child(query_row)
    _query=LineEdit.new()
    _query.placeholder_text="搜索地点（优先所选地图）"
    _query.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    _query.max_length=60
    query_row.add_child(_query)
    _query.text_changed.connect(func(_value:String): _clear_candidates())
    _query.text_submitted.connect(func(_value:String): _lookup())
    _search_button=_button(query_row,"搜索",_lookup)
    _pick=_list(right,166)
    _pick.name="CrossCandidates"
    _pick.item_selected.connect(func(_idx:int): _sync())
    _pick.item_activated.connect(func(_idx:int): _append())
    var place_actions := HBoxContainer.new()
    right.add_child(place_actions)
    _add_button=_button(place_actions,"添加选中地点",_append)
    _map_button=_button(place_actions,"在地图上标点",_request_pin_map)
    _map_button.tooltip_text="在当前地图上点选；选中候选时，打开该候选所在地图。"
    _make_pin_popup()
    var modes:=HBoxContainer.new()
    body.add_child(modes)
    modes.add_child(_label("过场动画",16))
    _mode=OptionButton.new()
    for caption in MODE_LABELS: _mode.add_item(caption)
    modes.add_child(_mode)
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

func _button(parent:Control,caption:String,action:Callable) -> Button:
    var b:=Button.new()
    b.text=caption
    parent.add_child(b)
    b.pressed.connect(action)
    return b

func _column(parent:Control,caption:String) -> VBoxContainer:
    var col:=VBoxContainer.new()
    col.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    parent.add_child(col)
    col.add_child(_label(caption,19))
    return col

func _list(parent:Control,min_y:int) -> ItemList:
    var list:=ItemList.new()
    list.custom_minimum_size=Vector2(315,min_y)
    list.text_overrun_behavior=TextServer.OVERRUN_TRIM_ELLIPSIS
    parent.add_child(list)
    return list

func start(areas:Array, active:String, seconds:float, draft:String) -> void:
    _duration=seconds
    _busy=false
    _mode.select(0)
    _pin_request_area=""
    _pin_popup.hide()
    _checkpoints.clear()
    _area_pick.clear()
    _area_pick.add_item("选择已下载地图")
    _area_pick.set_item_metadata(0,"")
    _area_pick.select(0)
    for area in areas:
        _area_pick.add_item(str(area))
        var i:=_area_pick.item_count-1
        _area_pick.set_item_metadata(i,area)
        if area==active: _area_pick.select(i)
    _query.clear()
    # Supply a first search term, without selecting any place or campus.
    var regex:=RegEx.create_from_string("^从([^。；，、\\n]{2,40}?)(?:乘公交|坐公交|坐地铁|坐高铁|坐火车|坐飞机|骑车|步行|开车)?到")
    var hit:=regex.search(draft.strip_edges())
    if hit: _query.text=hit.get_string(1)
    _clear_candidates()
    _refresh_queue()
    status_message("" if areas.size()>=2 else "请先下载至少两张地区地图。",areas.size()<2)
    popup_centered(Vector2i(780,490))

func _area() -> String:
    return str(_area_pick.get_selected_metadata())

func _clear_candidates() -> void:
    _pick.clear()
    _rows=[]
    _sync()

func _lookup() -> void:
    if _busy or _search_button.disabled: return
    _clear_candidates()
    set_working(true)
    lookup_requested.emit("checkpoint",_area(),_query.text.strip_edges())

func found(key:String,area:String,query:String,rows:Array) -> void:
    if key!="checkpoint" or not visible or _area()!=area or _query.text.strip_edges()!=query: return
    _rows=rows
    for row in rows:
        var row_area := str(row.get("area",area))
        var caption := "%s · %s" % [str(row.get("name","")),row_area]
        var k := _pick.add_item(caption)
        _pick.set_item_tooltip(k,"%s · %s" % [caption,str(row.get("category_label","地点"))])
    status_message("找到 %d 个候选。确认地图和名称后添加。" % rows.size() if not rows.is_empty() else "已下载地图中没有匹配地点。可换个简称，或直接在地图上标点。",rows.is_empty())
    _sync()

func set_working(value:bool) -> void:
    _busy=value
    _sync()

func status_message(message:String,error:bool=false) -> void:
    _status.text=message
    _status.add_theme_color_override("font_color",Color("#ffb9a6") if error else Color("#e0ecea"))

func _selected(list:ItemList) -> int:
    var indices:=list.get_selected_items()
    return -1 if indices.is_empty() else indices[0]

func _refresh_queue(index:int=-1) -> void:
    _queue.clear()
    for i in range(_checkpoints.size()):
        var stop:Dictionary=_checkpoints[i]
        _queue.add_item("%d. %s · %s" % [i+1,str(stop["place"].get("name","")),str(stop["area"])])
        _queue.set_item_tooltip(i,str(stop["area"]))
    if index>=0 and index<_queue.item_count: _queue.select(index)
    _sync()

func _append() -> void:
    if _busy or _add_button.disabled: return
    var row:Dictionary=_rows[_selected(_pick)]
    _add_checkpoint(str(row.get("area",_area())),row)

func _add_checkpoint(area:String, row:Dictionary) -> void:
    if area.is_empty() or _checkpoints.size()>=MAX_STOPS: return
    _checkpoints.append({"area":area,"place":row.duplicate(true)})
    status_message("")
    _refresh_queue(_checkpoints.size()-1)

func _make_pin_popup() -> void:
    _pin_popup=AcceptDialog.new()
    _pin_popup.name="CrossPinDialog"
    _pin_popup.dialog_hide_on_ok=false
    _pin_popup.ok_button_text="加到回放顺序"
    _pin_popup.theme=theme
    add_child(_pin_popup)
    var panel := VBoxContainer.new()
    panel.add_theme_constant_override("separation",10)
    _pin_popup.add_child(panel)
    _pin_caption=_label("点门口附近的道路。滚轮缩放，放大后可拖动。",15)
    panel.add_child(_pin_caption)
    _pin_canvas=PinPicker.new()
    _pin_canvas.name="CrossPinCanvas"
    _pin_canvas.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    _pin_canvas.custom_minimum_size=Vector2(650,315)
    panel.add_child(_pin_canvas)
    _pin_canvas.picked.connect(_mark_pin)
    var controls := HBoxContainer.new()
    controls.add_theme_constant_override("separation",8)
    panel.add_child(controls)
    _button(controls,"放大",func(): _pin_canvas.center_zoom(1.35))
    _button(controls,"缩小",func(): _pin_canvas.center_zoom(1.0/1.35))
    _pin_name=LineEdit.new()
    _pin_name.name="CrossPinName"
    _pin_name.placeholder_text="给地点起个名字（如：校区东门）"
    _pin_name.max_length=36
    _pin_name.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    _pin_name.text_changed.connect(func(_value:String): _sync_pin())
    _pin_name.text_submitted.connect(func(_value:String): _accept_pin())
    controls.add_child(_pin_name)
    _button(controls,"返回",func(): _pin_popup.hide())
    _pin_popup.confirmed.connect(_accept_pin)

func _request_pin_map() -> void:
    if _busy or _map_button.disabled: return
    var focus := {}
    var i := _selected(_pick)
    _pin_request_area=_area()
    if i>=0 and i<_rows.size():
        focus=_rows[i]
        _pin_request_area=str(focus.get("area",_pin_request_area))
    set_working(true)
    status_message("正在打开离线地图…")
    pin_map_requested.emit(_pin_request_area,focus)

func show_pin_map(area:String, data:Dictionary) -> void:
    set_working(false)
    if not visible or area!=_pin_request_area: return
    var payload := data.duplicate()
    payload["preview_only"]=false
    if not _pin_canvas.load_map(payload):
        status_message("地图没有加载成功，请重试。",true)
        return
    _pin_area=area
    _pin.clear()
    _pin_name.clear()
    _pin_caption.text="点门口附近的道路。滚轮缩放，放大后可拖动。"
    _pin_popup.title="地图标点 · "+area
    _pin_canvas.custom_minimum_size.y=340
    _sync_pin()
    status_message("")
    _pin_popup.popup_centered(Vector2i(810,480))
    var focus:Variant=payload.get("focus")
    if focus is Dictionary and focus.has("lon") and focus.has("lat"):
        _pin_canvas.center_on.call_deferred(float(focus["lon"]),float(focus["lat"]))

func _mark_pin(lon:float,lat:float) -> void:
    _pin={"lon":lon,"lat":lat}
    _pin_caption.text="已选 %.5f，%.5f。取个名字，然后加入回放。" % [lon,lat]
    _sync_pin()

func _sync_pin() -> void:
    _pin_popup.get_ok_button().disabled = _pin.is_empty() or _pin_name.text.strip_edges().length()<2

func _accept_pin() -> void:
    if not _pin_popup.visible or _pin_popup.get_ok_button().disabled: return
    var point := _pin.duplicate()
    _last_pin_id=maxi(_last_pin_id+1,int(Time.get_unix_time_from_system()*1000000.0))
    point["osm"]=str(_last_pin_id)
    point["name"]=_pin_name.text.strip_edges()
    point["kind"]="pin"
    point["category"]="user_pin"
    _add_checkpoint(_pin_area,point)
    _pin_popup.hide()

func _move(direction:int) -> void:
    var a:=_selected(_queue)
    var b:=a+direction
    if _busy or a<0 or b<0 or b>=_checkpoints.size(): return
    var entry:Dictionary=_checkpoints.pop_at(a)
    _checkpoints.insert(b,entry)
    _refresh_queue(b)

func _remove() -> void:
    var i:=_selected(_queue)
    if _busy or i<0: return
    _checkpoints.remove_at(i)
    _refresh_queue(mini(i,_checkpoints.size()-1))

func _sync() -> void:
    if not is_instance_valid(_status): return
    _area_pick.disabled=_busy
    _query.editable=not _busy
    _mode.disabled=_busy
    for list in [_queue,_pick]:
        list.mouse_filter=Control.MOUSE_FILTER_IGNORE if _busy else Control.MOUSE_FILTER_STOP
    _search_button.disabled=_busy or _area().is_empty() or _query.text.strip_edges().length()<2
    _add_button.disabled=_busy or _selected(_pick)<0 or _selected(_pick)>=_rows.size() or _checkpoints.size()>=MAX_STOPS
    _map_button.disabled=_busy or _area().is_empty() or _checkpoints.size()>=MAX_STOPS
    var i:=_selected(_queue)
    _up.disabled=_busy or i<=0
    _down.disabled=_busy or i<0 or i>=_checkpoints.size()-1
    _delete.disabled=_busy or i<0
    var areas:Dictionary={}
    var previous:Dictionary={}
    var duplicate:=false
    for row in _checkpoints:
        areas[row["area"]]=true
        var place:Dictionary=row["place"]
        if not previous.is_empty() and previous.get("kind")==place.get("kind"):
            if place.get("kind")=="pin":
                var a:=Vector2(float(previous["lon"]),float(previous["lat"]))
                var b:=Vector2(float(place["lon"]),float(place["lat"]))
                if a.distance_to(b)<0.000008: duplicate=true
            elif previous.get("osm")==place.get("osm"):
                duplicate=true
        previous=place
    _note.text="相邻地点重复，请删除一个。" if duplicate else ("至少选两张地区地图中的地点。" if _checkpoints.size()>=2 and areas.size()<2 else "按顺序添加地点（%d/%d）" % [_checkpoints.size(),MAX_STOPS])
    get_ok_button().disabled=_busy or areas.size()<2 or duplicate
    get_cancel_button().disabled=_busy

func _confirm() -> void:
    if get_ok_button().disabled: return
    set_working(true)
    bake_requested.emit({"checkpoints":_checkpoints.duplicate(true),
        "duration":_duration,"skip_confirmed":true,"visual_mode":MODE_KEYS[_mode.selected]})
