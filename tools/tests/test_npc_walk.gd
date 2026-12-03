extends SceneTree
const Walker=preload("res://scripts/player.gd")
const Pixels=preload("res://scripts/pixel_transport.gd")

func _initialize() -> void:
    var count:=0
    var families:={}
    for speaker in ["小周","老张","小林","小陈"]:
        var frames:=Pixels.person_frames(speaker)
        if families.has(frames):
            push_error("Unexpected duplicate test outfit")
            quit(1)
            return
        families[frames]=true
        for direction in Walker.DIRECTIONS:
            var idle: StringName="idle_"+direction
            var walk: StringName="walk_"+direction
            if not frames.has_animation(walk) or frames.get_frame_count(walk)!=4 or frames.get_animation_speed(walk)!=8.0 or not frames.get_animation_loop(walk):
                push_error("Missing walk loop: "+str(walk))
                quit(2)
                return
            var signatures:={}
            for i in range(4):
                var t:=frames.get_frame_texture(walk,i) as AtlasTexture
                if t.region.size!=Vector2(16,16):
                    push_error("Unexpected NPC frame size")
                    quit(3)
                    return
                var bytes:=t.atlas.get_image().get_region(Rect2i(t.region)).get_data()
                signatures[bytes.hex_encode()]=true
            if signatures.size()!=3 or Pixels.person(speaker,direction)!=frames.get_frame_texture(idle,0) or frames.get_frame_texture(walk,0)!=frames.get_frame_texture(idle,0):
                push_error("Standing and walking frames do not match expected cadence")
                quit(4)
                return
            count+=1
    print("NPC_WALK_OK: ",count," direction/outfit loops, three distinct poses per loop.")
    quit()
