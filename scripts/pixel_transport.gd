extends RefCounted
## The vehicle bodies are original; every person is from the player's Kenney atlas.
const Walker = preload("res://scripts/player.gd")
const CAR = preload("res://assets/pixel_transport/car.png")
const TRANSIT = {
    "bus": preload("res://assets/pixel_transport/bus.png"),
    "subway": preload("res://assets/pixel_transport/subway.png"),
    "train": preload("res://assets/pixel_transport/train.png"),
}
const PEOPLE = [
    {"hair":"spike","skin":"light","shirt":"blue","pants":"blue","prop":"bag",
        "hair_colors":[Color("#785845"),Color("#674639"),Color("#513b37")]},
    {"hair":"bald","skin":"medium","shirt":"ochre","pants":"black","prop":"cap"},
    {"hair":"spike","skin":"dark","shirt":"olive","pants":"black","accessory":"glasses",
        "hair_colors":[Color("#604739"),Color("#523a35"),Color("#423139")]},
    {"hair":"bob","skin":"light","shirt":"plum","pants":"blue",
        "hair_colors":[Color("#535067"),Color("#484253"),Color("#383447")]},
]
const FRAME := Color("#c68e4c")
const LIGHT := Color("#f3c66c")
const TIRE := Color("#414348")
const RUBBER := Color("#625d59")
const RIM := Color("#9fa7a0")
const BOLT := Color("#dad6a7")
static var _people: Dictionary
static var _riders: Dictionary


static func person(speaker: String, direction := "down") -> Texture2D:
    var facing := direction if direction in Walker.DIRECTIONS else "down"
    return person_frames(speaker).get_frame_texture("idle_"+facing,0)


static func person_frames(speaker: String) -> SpriteFrames:
    var family := 0
    for i in speaker.length():
        family = (family*31+speaker.unicode_at(i))%1009
    family%=PEOPLE.size()
    if not _people.has(family):
        var profile: Dictionary=PEOPLE[family]
        var atlas:=Walker.avatar_atlas(profile)
        if atlas!=null and profile.has("prop"):
            _decorate_walk_atlas(atlas,profile["prop"])
        _people[family]=Walker.frames_from_avatar_atlas(atlas)
    return _people[family]


static func _decorate_walk_atlas(atlas: Image, prop: String) -> void:
    # Generate just the prop layer. Anchor it to the head/shoulder in each pose,
    # not to the top-left corner of the sprite, so it follows the atlas bob.
    var size: Vector2i=Walker.FRAME_SIZE
    for row in Walker.DIRECTIONS.size():
        var direction: String=Walker.DIRECTIONS[row]
        var idle:=atlas.get_region(Rect2i(Vector2i(0,row*size.y),size))
        var anchor:=_head_anchor(idle)
        var layer:=Image.create_empty(size.x,size.y,false,Image.FORMAT_RGBA8)
        if prop=="bag":
            _bag(layer,direction)
        elif prop=="cap":
            _cap(layer,direction)
        for column in range(3):
            var cell:=Vector2i(column*size.x,row*size.y)
            var shift:=_head_anchor(atlas.get_region(Rect2i(cell,size)))-anchor
            var clipped:=Rect2i(shift,size).intersection(Rect2i(Vector2i.ZERO,size))
            if clipped.has_area():
                atlas.blend_rect(layer,Rect2i(clipped.position-shift,clipped.size),cell+clipped.position)


static func _head_anchor(pose: Image) -> Vector2i:
    var top:=pose.get_used_rect().position.y
    var lo:=pose.get_width()
    var hi:=-1
    for y in range(top,mini(top+5,pose.get_height())):
        for x in pose.get_width():
            if pose.get_pixel(x,y).a>.5:
                lo=mini(lo,x)
                hi=maxi(hi,x)
    return Vector2i(roundi((lo+hi)*.5),top)


static func _bag(im: Image, direction: String) -> void:
    var warm := Color("#a57950")
    var shade := Color("#684d3f")
    match direction:
        "left", "right":
            var x := 10 if direction=="left" else 3
            im.fill_rect(Rect2i(x,10,3,4),shade)
            im.fill_rect(Rect2i(x,10,2,3),warm)
        "up":
            im.fill_rect(Rect2i(5,11,6,4),shade)
            im.fill_rect(Rect2i(6,11,4,3),warm)
        _:
            im.fill_rect(Rect2i(4,10,1,3),warm)
            im.fill_rect(Rect2i(11,10,1,3),warm)


static func _cap(im: Image, direction: String) -> void:
    var rim := Color("#65473f")
    var mid := Color("#9b694e")
    var lit := Color("#cc9260")
    im.fill_rect(Rect2i(5,3,6,3),mid)
    im.fill_rect(Rect2i(6,3,4,1),lit)
    var brim := 3 if direction=="left" else (7 if direction=="right" else 4)
    im.fill_rect(Rect2i(brim,5,7 if direction=="down" else 6,1),rim)


static func _line(im: Image, a: Vector2i, b: Vector2i, color: Color) -> void:
    var n := maxi(absi(b.x-a.x),absi(b.y-a.y))
    if n==0:
        im.set_pixelv(a,color)
        return
    for i in range(n+1):
        im.set_pixelv(Vector2i(Vector2(a).lerp(Vector2(b),float(i)/float(n)).round()),color)


static func _wheel(im: Image,x: int,phase: int) -> void:
    for dy in range(-3,4):
        for dx in range(-3,4):
            var d := dx*dx+dy*dy
            if d>=6 and d<=12:
                im.set_pixel(x+dx,15+dy,TIRE if d>=9 else RUBBER)
            elif d==5:
                im.set_pixel(x+dx,15+dy,RIM)
    var spoke := Vector2i(1,1) if phase else Vector2i(2,0)
    _line(im,Vector2i(x,15)-spoke,Vector2i(x,15)+spoke,RIM)
    im.set_pixel(x,15,BOLT)


static func rider(phase: int) -> Texture2D:
    phase=posmod(phase,2)
    if _riders.has(phase):
        return _riders[phase]
    var im := Image.create_empty(24,20,false,Image.FORMAT_RGBA8)
    var source := Walker.avatar_idle_image({},"right")
    # Same hair/face pixels and red shirt as the walking player, with a seated pose.
    _wheel(im,5,phase)
    _wheel(im,18,1-phase)
    _line(im,Vector2i(5,15),Vector2i(9,11),FRAME)
    _line(im,Vector2i(5,15),Vector2i(12,15),LIGHT)
    _line(im,Vector2i(9,11),Vector2i(12,15),LIGHT)
    _line(im,Vector2i(12,15),Vector2i(16,11),FRAME)
    _line(im,Vector2i(9,11),Vector2i(16,11),LIGHT)
    _line(im,Vector2i(18,15),Vector2i(16,10),FRAME)
    _line(im,Vector2i(15,10),Vector2i(18,10),TIRE)
    _line(im,Vector2i(8,10),Vector2i(10,10),TIRE)
    im.blend_rect(source,Rect2i(0,2,16,8),Vector2i(3,0))
    im.blend_rect(source,Rect2i(0,10,16,2),Vector2i(2,8))
    var shirt: Color=Walker.SHIRT_COLORS["red"][1]
    var pants: Array=Walker.PANTS_COLORS["blue"]
    var skin: Color=Walker.SKIN_COLORS["medium"][0]
    _line(im,Vector2i(10,10),Vector2i(12,13),pants[1])
    _line(im,Vector2i(12,13),Vector2i(11,15 if phase else 16),pants[1])
    var near := 14 if phase else 13
    var tip := Vector2i(12,16 if phase else 14)
    _line(im,Vector2i(10,10),Vector2i(near,12),pants[0])
    _line(im,Vector2i(near,12),tip,pants[0])
    _line(im,tip,tip+Vector2i(1,0),TIRE)
    _line(im,Vector2i(13,8),Vector2i(15,10),shirt)
    im.set_pixel(16,10,skin)
    _riders[phase]=ImageTexture.create_from_image(im)
    return _riders[phase]


static func paint(canvas: CanvasItem, tex: Texture2D, foot: Vector2, pixels: float, east := true) -> void:
    var wh := (tex.get_size()*pixels).round().max(Vector2.ONE)
    canvas.draw_set_transform(foot.round(),0.0,Vector2(1.0 if east else -1.0,1.0))
    canvas.draw_texture_rect(tex,Rect2(Vector2(-roundf(wh.x*.5),-wh.y),wh),false)
    canvas.draw_set_transform(Vector2.ZERO)
