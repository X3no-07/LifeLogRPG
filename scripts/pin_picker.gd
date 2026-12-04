extends Control
signal picked(lon: float, lat: float)

var picture: ImageTexture
var map_bounds: Array = []
var marks: Array = []
var zoom := 1.0
var offset := Vector2.ZERO
var location := Vector2(-1,-1)
var pressed_at := Vector2.ZERO
var dragged := false
var holding := false
var read_only := false

func load_map(data:Dictionary) -> bool:
    var img:=Image.new()
    if img.load(str(data.get("map_path",""))) != OK: return false
    map_bounds=data.get("bbox",[])
    if map_bounds.size()!=4: return false
    marks=data.get("labels",[])
    picture=ImageTexture.create_from_image(img)
    zoom=1.0
    offset=Vector2.ZERO
    location=Vector2(-1,-1)
    read_only=bool(data.get("preview_only",false))
    custom_minimum_size.y=350 if read_only else 279
    clip_contents=true
    mouse_default_cursor_shape=Control.CURSOR_DRAG if read_only else Control.CURSOR_CROSS
    queue_redraw()
    return true

func _rectangle() -> Rect2:
    if picture==null: return Rect2()
    var wh:=picture.get_size()
    var scale_fit:=minf(size.x/wh.x,size.y/wh.y)
    var dim:=wh*scale_fit*zoom
    return Rect2((size-dim)*0.5+offset,dim)

func _bound() -> void:
    var b:=_rectangle()
    var dx:=maxf(0,(b.size.x-size.x)*.5)
    var dy:=maxf(0,(b.size.y-size.y)*.5)
    offset=Vector2(clampf(offset.x,-dx,dx),clampf(offset.y,-dy,dy))

func _zoom_notch(factor:float, at:Vector2) -> void:
    if picture==null: return
    var old:=_rectangle()
    var uv:=(at-old.position)/old.size
    zoom=clampf(zoom*factor,1.0,6.5)
    var now:=_rectangle()
    offset+=at-(now.position+now.size*uv)
    _bound()
    queue_redraw()

func center_zoom(factor:float) -> void:
    _zoom_notch(factor,size/2.0)

func center_on(lon:float,lat:float) -> void:
    if picture==null or map_bounds.size()!=4 or size.x<=0.0 or size.y<=0.0: return
    location=Vector2(inverse_lerp(float(map_bounds[0]),float(map_bounds[2]),lon),
        inverse_lerp(float(map_bounds[3]),float(map_bounds[1]),lat))
    if location.x<0.0 or location.y<0.0 or location.x>1.0 or location.y>1.0:
        location=Vector2(-1,-1)
        return
    zoom=1.65
    offset=Vector2.ZERO
    var r:=_rectangle()
    offset=size/2.0-(r.position+r.size*location)
    _bound()
    queue_redraw()


func _gui_input(event:InputEvent) -> void:
    if picture==null: return
    if event is InputEventMouseButton:
        if event.button_index in [MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN]:
            if event.pressed: _zoom_notch(1.25 if event.button_index==MOUSE_BUTTON_WHEEL_UP else 0.8,event.position)
            accept_event()
        elif event.button_index==MOUSE_BUTTON_LEFT:
            if event.pressed:
                holding=true
                dragged=false
                pressed_at=event.position
            elif holding:
                holding=false
                var r:=_rectangle()
                if not read_only and not dragged and r.has_point(event.position):
                    location=(event.position-r.position)/r.size
                    var lon:=lerpf(float(map_bounds[0]),float(map_bounds[2]),location.x)
                    var lat:=lerpf(float(map_bounds[3]),float(map_bounds[1]),location.y)
                    picked.emit(lon,lat)
                    queue_redraw()
            accept_event()
    elif event is InputEventMouseMotion and holding:
        if event.position.distance_to(pressed_at)>5.0: dragged=true
        if dragged:
            offset+=event.relative
            _bound()
            queue_redraw()
        accept_event()

func _draw() -> void:
    draw_rect(Rect2(Vector2.ZERO,size),Color("#16262c"))
    if picture==null: return
    var r:=_rectangle()
    draw_texture_rect(picture,r,false)
    var font:=ThemeDB.fallback_font
    var used:Array[Rect2]=[]
    for item in marks:
        if not item is Array or item.size()<3: continue
        var center:=r.position+r.size*Vector2(float(item[1]),float(item[2]))
        if not Rect2(Vector2.ZERO,size).has_point(center): continue
        var name:=str(item[0])
        var w:=font.get_string_size(name,HORIZONTAL_ALIGNMENT_LEFT,-1,12).x
        var tag:=Rect2(center.x+5,center.y-15,w+8,17)
        if tag.end.x>size.x or tag.position.y<0: continue
        if used.any(func(rect:Rect2): return rect.grow(3).intersects(tag)): continue
        used.append(tag)
        draw_circle(center,2.7,Color("#f3d888"))
        draw_rect(tag,Color("#1a3038"))
        draw_string(font,tag.position+Vector2(4,13),name,HORIZONTAL_ALIGNMENT_LEFT,-1,12,Color("#eee8cd"))
    if location.x>=0:
        var pt:=r.position+r.size*location
        draw_circle(pt,8,Color("#101e24"))
        draw_circle(pt,5,Color("#f9cd6f"))
        draw_arc(pt,11,0.,TAU,20,Color("#fff3c8"),1.2,true)
