extends RefCounted

static func for_display() -> Font:
    # Web cannot load system fonts. Bundle an OFL CJK font so public place
    # names and the existing Chinese launcher remain readable.
    if OS.has_feature("web"):
        var bundled := load("res://assets/fonts/NotoSansSC-Regular.otf") as Font
        if bundled: return bundled
    var system := SystemFont.new()
    system.font_names = PackedStringArray(["Microsoft YaHei UI", "Noto Sans CJK SC", "Noto Sans CJK JP", "Segoe UI", "DejaVu Sans"])
    return system
