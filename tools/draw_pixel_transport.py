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


if __name__ == "__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    car()
    transit("bus","#e7ae54","#946039","#fff0c0")
    transit("subway","#f1e7cf","#427875","#60babb")
    transit("train","#eae9e0","#374c80","#759cdf")
