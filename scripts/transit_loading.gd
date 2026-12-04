extends CanvasLayer
## Black loading transition using the original transit-screens GIF frames.
const FRAMES := {
    "bus": preload("res://assets/transit/bus-frames.png"),
    "subway": preload("res://assets/transit/subway-frames.png"),
    "train": preload("res://assets/transit/train-frames.png"),
    "airplane": preload("res://assets/transit/airplane-frames.png"),
    "hsr": preload("res://assets/transit/hsr-frames.png"),
}
const FRAME_SECONDS := .12
const FRAME_COUNT := 6
const FRAME_SIZE := Vector2i(160, 120)
var _screen: ColorRect
var _sprite: TextureRect
var _frame: AtlasTexture
var _mode := ""
var _caption: Label

func _ready() -> void:
    layer = 200
    _screen = ColorRect.new()
    _screen.color = Color.BLACK
    _screen.mouse_filter = Control.MOUSE_FILTER_STOP
    add_child(_screen)
    _screen.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    _frame = AtlasTexture.new()
    _frame.filter_clip = true
    _sprite = TextureRect.new()
    _sprite.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
    _sprite.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
    _sprite.texture = _frame
    _sprite.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _screen.add_child(_sprite)
    _sprite.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_RIGHT)
    _sprite.offset_left = -190
    _sprite.offset_top = -178
    _sprite.offset_right = -30
    _sprite.offset_bottom = -58
    _caption=Label.new()
    _caption.text = "loading..."
    _caption.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _caption.add_theme_font_size_override("font_size", 22)
    _caption.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _screen.add_child(_caption)
    _caption.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_RIGHT)
    _caption.offset_left = -190
    _caption.offset_top = -57
    _caption.offset_right = -30
    _caption.offset_bottom = -25
    hide()

func show_frame(mode: String, elapsed: float) -> void:
    var known:=FRAMES.has(mode)
    _sprite.visible=known
    _caption.text="loading..." if known else "loading"+".".repeat(1+int(floor(maxf(0.0,elapsed)/0.2))%3)
    if not known:
        show()
        return
    var visual:=mode
    if _mode != visual:
        _mode = visual
        _frame.atlas = FRAMES[visual]
    var cell := int(floor(maxf(0.0,elapsed) / FRAME_SECONDS)) % FRAME_COUNT
    _frame.region = Rect2(cell * FRAME_SIZE.x, 0, FRAME_SIZE.x, FRAME_SIZE.y)
    show()
