extends RefCounted
## Small original raster sprites, shared by the map, dialogue and transit scenes.
const CAR = preload("res://assets/pixel_transport/car.png")
const BIKE = [preload("res://assets/pixel_transport/bike0.png"), preload("res://assets/pixel_transport/bike1.png")]
const TRANSIT = {
    "bus": preload("res://assets/pixel_transport/bus.png"),
    "subway": preload("res://assets/pixel_transport/subway.png"),
    "train": preload("res://assets/pixel_transport/train.png"),
}
const PEOPLE = [
    preload("res://assets/pixel_transport/npc_backpack.png"),
    preload("res://assets/pixel_transport/npc_beret.png"),
    preload("res://assets/pixel_transport/npc_hoodie.png"),
    preload("res://assets/pixel_transport/npc_coat.png"),
]

static func person(speaker: String) -> Texture2D:
    # Same speaker retains their outfit across replays and when seeking.
    var family := 0
    for i in speaker.length():
        family = (family * 31 + speaker.unicode_at(i)) % 1009
    return PEOPLE[family % PEOPLE.size()]

static func paint(canvas: CanvasItem, tex: Texture2D, foot: Vector2, pixels: float, east := true) -> void:
    var wh := (tex.get_size() * pixels).round().max(Vector2.ONE)
    canvas.draw_set_transform(foot.round(), 0.0, Vector2(1.0 if east else -1.0, 1.0))
    canvas.draw_texture_rect(tex, Rect2(Vector2(-roundf(wh.x * .5), -wh.y), wh), false)
    canvas.draw_set_transform(Vector2.ZERO)
