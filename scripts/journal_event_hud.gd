extends CanvasLayer

var _panel: PanelContainer
var _title: Label
var _body: Label
var _current := ""

func _ready() -> void:
    layer=21
    var style:=StyleBoxFlat.new()
    style.bg_color=Color("#14272f")
    style.border_color=Color("#648482")
    style.set_border_width_all(1)
    style.set_corner_radius_all(12)
    style.content_margin_left=18
    style.content_margin_right=18
    style.content_margin_top=11
    style.content_margin_bottom=12
    var font:=SystemFont.new()
    font.font_names=PackedStringArray(["Microsoft YaHei UI","Noto Sans CJK SC","Noto Sans CJK JP","Segoe UI"])
    _panel=PanelContainer.new()
    _panel.mouse_filter=Control.MOUSE_FILTER_IGNORE
    _panel.add_theme_stylebox_override("panel",style)
    _panel.position=Vector2(370,563)
    _panel.custom_minimum_size=Vector2(540,0)
    add_child(_panel)
    var stack:=VBoxContainer.new()
    stack.mouse_filter=Control.MOUSE_FILTER_IGNORE
    stack.add_theme_constant_override("separation",5)
    _panel.add_child(stack)
    _title=_text(font,15,Color("#a7d8c5"))
    _title.text_overrun_behavior=TextServer.OVERRUN_TRIM_ELLIPSIS
    stack.add_child(_title)
    _body=_text(font,21,Color("#f6ecd7"))
    _body.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    _body.max_lines_visible=2
    _body.text_overrun_behavior=TextServer.OVERRUN_TRIM_ELLIPSIS
    stack.add_child(_body)
    _panel.hide()

func _text(font:Font,n:int,color:Color) -> Label:
    var lbl:=Label.new()
    lbl.mouse_filter=Control.MOUSE_FILTER_IGNORE
    lbl.add_theme_font_override("font",font)
    lbl.add_theme_font_size_override("font_size",n)
    lbl.add_theme_color_override("font_color",color)
    return lbl

func active_at(events:Array,time:float) -> Dictionary:
    var stay:Dictionary={}
    for row in events:
        if row is Dictionary and time>=float(row.get("t0",0)) and time<float(row.get("t1",0)):
            if row.get("kind")=="speech": return row
            stay=row
    return stay

func update(events:Array,time:float) -> void:
    if not is_instance_valid(_panel): return
    var row:=active_at(events,time)
    if row.is_empty():
        _panel.hide()
        _current=""
        return
    var speech:=str(row.get("kind",""))=="speech"
    var activity:=str(row.get("kind",""))=="activity"
    var title:="日记记录" if activity else (("%s · 日记原话" if speech else "%s · 到站停留") % str(row.get("stop","地点")))
    if speech and not str(row.get("speaker","")).is_empty():
        title+=" · "+str(row["speaker"])
    var message:="「%s」" % str(row.get("text","")) if speech else "在这里停一会儿，随后继续出发。"
    if activity: message=str(row.get("text",""))
    if not speech and not activity and row.get("room")=="wanda_lobby":message="在大厅停留，离开后接着走原路线。"
    var key:=title+"\n"+message
    if key!=_current:
        _title.text=title
        _body.text=message
        _panel.reset_size()
        _current=key
    _panel.show()
