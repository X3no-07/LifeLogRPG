extends RefCounted
# One schematic demo, never represented as mapped interior geometry.
const CENTER := Vector2(638,373)
const ENTRY := Vector2(9,13.2)
const LINGER := Vector2(9,7.25)

static func project(v:Vector2, turns:int,rise:float=0) -> Vector2:
    var q:=(v-Vector2(9,6.5)).rotated(turns*PI/2)
    return (CENTER+Vector2((q.x-q.y)*23,(q.x+q.y)*11.5-rise)).round()

static func turn_for_heading(v:Vector2) -> int:
    var best:=-2.0
    var k:=0
    for i in range(4):
        var dot:=(project(LINGER,i)-project(ENTRY,i)).normalized().dot(v.normalized())
        if dot>best:
            best=dot
            k=i
    return k

static func tint(c:Color,a:float) -> Color:
    return Color(c.r,c.g,c.b,c.a*a)

static func plate(on:CanvasItem,b:Rect2,t:int,z:float,c:Color,a:float) -> void:
    var p:=b.position
    var e:=b.end
    on.draw_colored_polygon(PackedVector2Array([project(p,t,z),project(Vector2(e.x,p.y),t,z),project(e,t,z),project(Vector2(p.x,e.y),t,z)]),tint(c,a))

static func cube(on:CanvasItem,b:Rect2,z:float,t:int,c:Color,a:float) -> void:
    var p:=b.position
    var e:=b.end
    var v:=[p,Vector2(e.x,p.y),e,Vector2(p.x,e.y)]
    var order:=[0,1,2,3]
    order.sort_custom(func(i:int,j:int) -> bool: return (project(v[i],t).y+project(v[(i+1)%4],t).y)<(project(v[j],t).y+project(v[(j+1)%4],t).y))
    for k in order:
        var j:=(int(k)+1)%4
        on.draw_colored_polygon(PackedVector2Array([project(v[k],t),project(v[j],t),project(v[j],t,z),project(v[k],t,z)]),tint(c.darkened(.21 if int(k)%2==0 else .36),a))
    plate(on,b,t,z,c,a)

static func label(on:CanvasItem,font:Font,msg:String,at:Vector2,a:float) -> void:
    var n:=font.get_string_size(msg,HORIZONTAL_ALIGNMENT_LEFT,-1,17)
    on.draw_rect(Rect2(at-Vector2(n.x/2+8,17),Vector2(n.x+16,24)),tint(Color("#253734"),a))
    on.draw_string(font,at-Vector2(n.x/2,0),msg,HORIZONTAL_ALIGNMENT_LEFT,-1,17,tint(Color("#f0e8c9"),a))

static func paint(on:CanvasItem,font:Font,t:int,a:float) -> void:
    on.draw_rect(Rect2(0,0,1280,782),tint(Color("#24332f"),a))
    plate(on,Rect2(-.3,-.3,18.6,13.6),t,0,Color("#a59877"),a)
    var colors:=[Color("#d8c9a2"),Color("#cfc09a"),Color("#dccda7"),Color("#d2c49e")]
    for y in range(13):
        for x in range(18):
            plate(on,Rect2(x+.025,y+.025,.95,.95),t,2,colors[(x*11+y*7+x*y)%4],a)
    plate(on,Rect2(7.35,10.9,3.3,2.1),t,3,Color("#607a76"),a)
    plate(on,Rect2(7.2,5.2,3.6,3.5),t,3,Color("#e0cf9e"),a)
    var furniture:Array[Dictionary]=[]
    for b in [Rect2(-.18,0,.28,13),Rect2(17.9,0,.28,13),Rect2(0,-.18,18,.28),Rect2(0,12.9,7.35,.28),Rect2(10.65,12.9,7.35,.28)]:
        furniture.append({"b":b,"h":11.0 if project(b.get_center(),t).y>CENTER.y else 61.0,"c":Color("#c4bd9f"),"k":"wall"})
    for b in [Rect2(1,1.05,4.1,2.65),Rect2(12.9,1.05,4.1,2.65),Rect2(1.1,5.05,2.5,2.35),Rect2(14.4,5.05,2.5,2.35)]:
        furniture.append({"b":b,"h":31.0,"c":Color("#809093"),"k":"shop"})
    furniture.append({"b":Rect2(7.15,3.5,3.7,1.15),"h":15.0,"c":Color("#b38969"),"k":"desk"})
    for q in [Vector2(5.1,8.2),Vector2(12.1,8.2),Vector2(5.1,10.1),Vector2(12.1,10.1)]:
        furniture.append({"b":Rect2(q,Vector2(.85,.85)),"h":15.0,"c":Color("#647a5d"),"k":"plant"})
    for b in [Rect2(3.65,8.5,1.3,.65),Rect2(13,8.5,1.3,.65),Rect2(6.55,6.4,.52,1.9),Rect2(10.93,6.4,.52,1.9)]:
        furniture.append({"b":b,"h":8.0,"c":Color("#a57b60"),"k":"bench"})
    for q in [Vector2(7.15,12.35),Vector2(10.35,12.35)]:
        furniture.append({"b":Rect2(q,Vector2(.5,.62)),"h":33.0,"c":Color("#c6b68b"),"k":"entry"})
    furniture.sort_custom(func(x:Dictionary,y:Dictionary) -> bool: return project(x["b"].get_center(),t).y<project(y["b"].get_center(),t).y)
    for item in furniture:
        var b:Rect2=item["b"]
        var h:float=item["h"]
        cube(on,b,h,t,item["c"],a)
        if item["k"]=="shop":
            plate(on,b.grow(-.13),t,h+1,Color("#627e80"),a)
        elif item["k"]=="plant":
            cube(on,b.grow(-.18),h+5,t,Color("#819869"),a)
    label(on,font,"入口示意",project(Vector2(9,13.6),t)-Vector2(0,6),a)
    label(on,font,"服务台",project(Vector2(9,3.75),t)-Vector2(0,24),a)
