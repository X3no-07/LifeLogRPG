extends SceneTree
## A developer preview. It plays the actual SpriteFrames without engaging map routing.
const Walker=preload("res://scripts/player.gd")
const Pixels=preload("res://scripts/pixel_transport.gd")

class WalkerBoard extends Node2D:
    const ROLES = ["小周","老张","小林","小陈"]
    const OUTFITS = ["蓝衣 · 背包","棕帽","绿衣 · 眼镜","长发 · 紫衣"]
    const FACING = ["正面 ↓","背面 ↑","左侧 ←","右侧 →"]
    const ROW_Y = 176.0
    const STEP_Y = 133.0
    const FIRST = 230.0
    const STEP_X = 247.0
    var font: SystemFont
    var sprites: Array[AnimatedSprite2D]=[]
    var paused := false

    func _ready() -> void:
        texture_filter=CanvasItem.TEXTURE_FILTER_NEAREST
        font=SystemFont.new()
        font.font_names=PackedStringArray(["Microsoft YaHei UI","Noto Sans CJK SC","Noto Sans CJK JP"])
        for row in ROLES.size():
            var frames:=Pixels.person_frames(ROLES[row])
            for col in Walker.DIRECTIONS.size():
                var s:=AnimatedSprite2D.new()
                s.sprite_frames=frames
                s.centered=false
                s.offset=Vector2(-8,-16)
                s.scale=Vector2.ONE*5.0
                s.position=Vector2(FIRST+111+col*STEP_X,ROW_Y+104+row*STEP_Y)
                add_child(s)
                s.play("walk_"+Walker.DIRECTIONS[col])
                sprites.append(s)

    func _draw() -> void:
        draw_rect(Rect2(0,0,1280,782),Color("#0e1a20"))
        draw_string(font,Vector2(40,50),"LifeLogRPG  /  NPC 四向走路帧",HORIZONTAL_ALIGNMENT_LEFT,-1,35,Color("#eef0e4"))
        draw_string(font,Vector2(41,91),"四套人物沿用主角图集 · 同一个脚底对齐点 · 原地播放，方便看清动作",HORIZONTAL_ALIGNMENT_LEFT,-1,19,Color("#a9c3bd"))
        for col in FACING.size():
            draw_string(font,Vector2(FIRST+70+col*STEP_X,143),FACING[col],HORIZONTAL_ALIGNMENT_LEFT,-1,23,Color("#b8d3c8"))
        for row in ROLES.size():
            var y:=ROW_Y+row*STEP_Y
            draw_string(font,Vector2(41,y+46),ROLES[row],HORIZONTAL_ALIGNMENT_LEFT,-1,27,Color("#f2d9aa"))
            draw_string(font,Vector2(42,y+82),OUTFITS[row],HORIZONTAL_ALIGNMENT_LEFT,-1,17,Color("#a9c3bd"))
            for col in FACING.size():
                var x:=FIRST+col*STEP_X
                var card:=StyleBoxFlat.new()
                card.bg_color=Color("#263739") if row%2 else Color("#2a3936")
                card.border_color=Color("#465f5f")
                card.set_border_width_all(1)
                card.set_corner_radius_all(12)
                draw_style_box(card,Rect2(x,y,222,117))
                draw_set_transform(Vector2(x+111,y+103),0.0,Vector2(1,.22))
                draw_circle(Vector2.ZERO,36,Color("#17272b"))
                draw_set_transform(Vector2.ZERO)
        draw_string(font,Vector2(40,747),"每个方向三张不同姿势，按四帧循环  /  原速每秒 8 帧  /  只预览动画，不沿路线移动",HORIZONTAL_ALIGNMENT_LEFT,-1,17,Color("#9db8b8"))
        draw_string(font,Vector2(985,747),"Space  暂停    Esc  退出",HORIZONTAL_ALIGNMENT_LEFT,-1,16,Color("#9db8b8"))

    func _unhandled_input(event: InputEvent) -> void:
        if event is InputEventKey and event.pressed and not event.echo:
            if event.keycode==KEY_ESCAPE:
                get_tree().quit()
            if event.keycode==KEY_SPACE:
                paused=not paused
                for s in sprites:
                    if paused: s.pause()
                    else: s.play()

func _initialize() -> void:
    call_deferred("_open_preview")

func _open_preview() -> void:
    root.add_child(WalkerBoard.new())
