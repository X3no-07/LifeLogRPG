"""Rebuild the hand-authored, low-resolution replay sprites (Pillow only)."""
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "assets" / "pixel_transport"
INK = "#233039"
RUBBER = "#1a2531"
EDGE = "#374750"
GLASS = "#427787"
SHINE = "#a6d7d5"


def canvas(w, h):
    im = Image.new("RGBA", (w, h))
    return im, ImageDraw.Draw(im)


def finish(im, name):
    im.save(OUT / (name + ".png"))


def car():
    im, d = canvas(48, 32)
    d.ellipse((3, 21, 45, 30), fill=(23, 35, 45, 113))
    d.polygon([(3,16),(9,13),(15,5),(33,5),(39,12),(45,16),(46,22),(41,27),(9,27),(3,23)], fill=INK)
    d.polygon([(5,17),(13,15),(30,16),(43,14),(44,21),(38,25),(8,24),(5,22)], fill="#326c72")
    d.polygon([(6,17),(14,14),(33,14),(43,15),(39,19),(18,19)], fill="#52a89e")
    d.polygon([(10,14),(17,6),(32,6),(38,13),(33,17),(16,16)], fill="#7fc7af")
    d.polygon([(16,8),(17,11),(15,14),(12,14)], fill="#426879")
    d.polygon([(18,10),(25,10),(25,15),(17,14)], fill="#31596c")
    d.polygon([(27,10),(33,10),(35,14),(27,15)], fill="#417e90")
    d.polygon([(31,7),(33,7),(38,12),(36,14),(33,10)], fill=GLASS)
    d.line([(17,7),(29,7)], fill="#c6e8c7", width=1)
    d.line([(26,16),(26,22)], fill="#254f59", width=1)
    d.line([(28,18),(30,18)], fill="#9fd8bc", width=1)
    for x in (11,34):
        d.ellipse((x-4,20,x+4,28),fill=RUBBER)
        d.ellipse((x-2,22,x+2,26),fill="#68787a")
        d.point((x,23),fill="#c5d3ce")
    d.rectangle((40,17,44,19), fill="#ffdf8a")
    d.point((44,17), fill="#fff2cc")
    d.rectangle((4,18,7,20),fill="#e76559")
    d.line([(40,22),(44,22)],fill="#81b2ad")
    finish(im, "car")


def bike(phase):
    im, d = canvas(42, 36)
    d.ellipse((2, 27, 39, 34), fill=(23,35,45,105))
    for x in (9,32):
        d.ellipse((x-7,18,x+7,32),fill=RUBBER)
        d.ellipse((x-5,20,x+5,30),fill="#8aabab")
        d.ellipse((x-4,21,x+4,29),fill=(0,0,0,0))
        d.line([(x,21),(x,29)],fill="#5f7c80")
        d.line([(x-4,25),(x+4,25)],fill="#5f7c80")
        d.rectangle((x-1,24,x+1,26),fill="#d6e4cf")
    edges=[[(9,25),(16,17),(21,26),(9,25)],[(16,17),(28,16),(21,26)],[(32,25),(28,16),(29,13)]]
    for a in edges:
        d.line(a,fill=INK,width=4)
        d.line(a,fill="#f4c86d",width=2)
    d.line([(26,13),(31,13),(32,15)],fill=INK,width=2)
    d.line([(14,17),(19,17)],fill="#273943",width=2)
    # Back foot and near leg alternate while the rider stays seated.
    knee = (24,20 if phase else 22)
    foot = (22,28 if phase else 24)
    d.line([(17,15),(21,21),(23,25)],fill="#293e54",width=4)
    d.line([(18,16),knee,foot],fill="#578294",width=4)
    d.line([foot,(foot[0]+3,foot[1])],fill=INK,width=2)
    d.polygon([(15,9),(21,8),(24,11),(21,17),(16,19),(13,16)],fill=INK)
    d.polygon([(16,10),(21,9),(23,12),(20,16),(16,17),(14,15)],fill="#c36146")
    d.polygon([(15,10),(18,10),(17,15),(14,16),(12,14)],fill="#e6a661")
    d.line([(22,11),(25,13),(28,13)],fill="#ab513f",width=4)
    d.point((29,13),fill="#edb18a")
    d.ellipse((18,2,28,11),fill=INK)
    d.polygon([(19,6),(27,6),(27,9),(25,11),(21,10),(20,8)],fill="#efb285")
    d.polygon([(18,6),(19,3),(21,2),(26,2),(28,4),(29,6)],fill="#f4c45d")
    d.line([(19,6),(29,6)],fill="#764b3f",width=1)
    d.line([(22,3),(25,3)],fill="#fff09a")
    finish(im, f"bike{phase}")


def transit(kind, main, dark, stripe):
    im,d=canvas(96,48)
    d.ellipse((2,36,94,46),fill=(8,16,22,120))
    # The transit cards use three different silhouettes, not one recolored bus.
    front = 92 if kind=="bus" else (94 if kind=="train" else 92)
    roof = [(3,13),(9,7),(76,7),(86,9),(front,15)] if kind=="bus" else (
        [(2,14),(8,10),(70,10),(79,12),(89,18),(94,26)] if kind=="train" else [(3,14),(9,6),(72,6),(85,10),(92,19)])
    d.polygon(roof+[(front,34),(86,42),(6,42),(2,34)], fill=INK)
    inner=[(4,15),(10,roof[1][1]+2),(72,roof[2][1]+2),(82,13),(front-2,20),(front-2,33),(85,39),(7,39),(4,34)]
    d.polygon(inner,fill=main)
    d.line([(10,roof[1][1]+3),(70,roof[2][1]+3)],fill="#e8ebd3",width=2)
    d.rectangle((5,28,83,31),fill=stripe)
    d.rectangle((5,34,84,38),fill=dark)
    xmax=64 if kind=="bus" else 72
    d.rectangle((7,15,xmax,25), fill=GLASS)
    for x in range(8,xmax-5,13):
        d.rectangle((x,16,x+8,23), fill=SHINE)
        d.line([(x,16),(x+7,16)], fill="#def1e1")
    if kind=="bus":
        d.rectangle((67,15,77,34),fill="#39565c")
        d.rectangle((68,16,71,26),fill=SHINE)
        d.rectangle((73,16,76,26),fill="#7bb6bb")
        d.polygon([(80,15),(86,17),(89,22),(89,26),(80,26)], fill=GLASS)
        d.rectangle((88,31,90,33),fill="#ffeaad")
        for x in (17,72):
            d.ellipse((x-5,33,x+5,44),fill=RUBBER)
            d.ellipse((x-2,36,x+2,41),fill="#859698")
    else:
        d.rectangle((30,15,33,30),fill=dark)
        d.rectangle((56,15,59,30),fill=dark)
        d.polygon([(76,14),(84,17),(90,22),(90,26),(76,26)],fill="#34596a")
        d.line([(78,16),(86,20)],fill=SHINE,width=2)
        d.rectangle((10,39,22,42),fill=RUBBER)
        d.rectangle((64,39,77,42),fill=RUBBER)
        d.rectangle((86,31,91,33),fill="#fff1b5")
    if kind=="train":
        d.line([(10,29),(70,29),(91,32)],fill=dark,width=2)
    finish(im,kind)


def npc(kind, coat, shade, hair, skin):
    im,d=canvas(22,32)
    d.ellipse((3,27,20,31),fill=(26,38,40,94))
    d.polygon([(6,11),(15,11),(19,16),(17,23),(15,25),(15,28),(11,28),(10,24),(9,28),(5,28),(5,22),(3,20),(3,16)],fill=INK)
    d.rectangle((6,22,9,26),fill="#4a6579")
    d.rectangle((11,22,14,26),fill="#405866")
    d.rectangle((5,27,9,28),fill=RUBBER)
    d.rectangle((11,27,15,28),fill=RUBBER)
    d.polygon([(6,12),(15,12),(17,16),(16,21),(6,22),(4,18)],fill=coat)
    d.rectangle((13,14,15,21),fill=shade)
    d.rectangle((4,19,5,21),fill=skin)
    d.rectangle((17,18,18,20),fill=skin)
    if kind=="backpack":
        d.rounded_rectangle((13,12,20,21),radius=2,fill="#674e3f",outline=INK)
        d.rectangle((14,14,18,18),fill="#cfa870")
        d.line([(7,13),(7,18)],fill="#e2be88",width=2)
    if kind=="coat":
        d.polygon([(6,14),(14,14),(17,24),(13,25),(5,24)],fill=coat)
        d.line([(11,15),(11,23)],fill=shade)
    d.rounded_rectangle((5,2,16,13),radius=3,fill=INK)
    d.rounded_rectangle((6,3,15,12),radius=2,fill=hair)
    d.rectangle((7,6,14,11),fill=skin)
    d.rectangle((8,7,9,8),fill="#293a45")
    d.rectangle((12,7,13,8),fill="#293a45")
    d.rectangle((8,10,13,11),fill="#d5886e")
    d.line([(7,5),(13,5)],fill=hair,width=2)
    if kind=="beret":
        d.polygon([(4,5),(6,2),(9,1),(15,2),(17,4),(16,6),(4,6)],fill=INK)
        d.line([(6,4),(15,4)],fill="#c27c55",width=2)
        d.rectangle((10,12,14,14),fill="#f3c068")
        d.rectangle((12,14,14,18),fill="#db9556")
    if kind=="coat":
        d.line([(6,5),(6,14),(8,15)],fill=hair,width=3)
        d.line([(15,5),(15,13),(16,14)],fill=hair,width=3)
        d.point((13,5),fill="#e9b5a5")
    if kind=="hoodie":
        d.arc((4,1,17,14),182,355,fill="#94bb7f",width=2)
        d.line([(5,10),(7,13),(14,13),(16,10)],fill=coat,width=2)
        d.rectangle((8,17,13,19),fill="#98b67b")
        d.point((9,15),fill="#d8dfb4")
        d.point((12,15),fill="#d8dfb4")
    finish(im,"npc_"+kind)


if __name__ == "__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    car()
    bike(0); bike(1)
    transit("bus","#e7ae54","#946039","#fff0c0")
    transit("subway","#f1e7cf","#427875","#60babb")
    transit("train","#eae9e0","#374c80","#759cdf")
    npc("backpack","#618fba","#47677e","#503e39","#efbb91")
    npc("beret","#a65d57","#843e51","#433638","#dca581")
    npc("hoodie","#699360","#456d59","#413941","#ba805f")
    npc("coat","#8d7098","#6a537c","#292b38","#f0bd9d")
