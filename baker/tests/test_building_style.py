from collections import Counter
from PIL import Image, ImageDraw
from baker.building_art import art
from baker.building_style import archetype, footprint_area

LARGE=[(116.60,35.4),(116.601,35.4),(116.601,35.4008),(116.60,35.4008)]
TINY=[(116.60,35.4),(116.60008,35.4),(116.60008,35.40008),(116.60,35.40008)]

def test_prefer_known_uses():
    assert archetype(dict(nodes=LARGE,name='济宁太白路万达广场',building='commercial'))=='mall'
    assert archetype(dict(nodes=LARGE,tags={'shop':'mall'}))=='mall'
    assert archetype(dict(nodes=LARGE,tags={'building':'warehouse'}))=='industrial'
    assert archetype(dict(nodes=LARGE,tags={'amenity':'school'}))=='civic'
    assert archetype(dict(nodes=LARGE,tags={'building':'church'}))=='sacred'
    assert archetype(dict(nodes=LARGE,building='apartments',levels=11))=='apartments'
    assert archetype(dict(nodes=LARGE,tags={'building':'office'}))=='tower'

def test_no_use_is_guessed_from_size_alone():
    assert archetype(dict(nodes=LARGE,building='yes'))=='wide'
    assert archetype(dict(nodes=TINY,building='yes',height_m=7))=='house'
    assert archetype(dict(nodes=TINY,building='yes',height_m=14))=='apartments'
    assert archetype(dict(nodes=TINY,building='yes',height_m=42))=='tower'
    assert archetype(dict(nodes=TINY,tags={'height':'NaN'}))=='house'
    assert footprint_area(LARGE)==footprint_area(list(reversed(LARGE))+[LARGE[-1]]) or abs(footprint_area(LARGE)-footprint_area(list(reversed(LARGE))))<1

def test_same_outline_height_and_distinct_facades():
    bounds=Counter()
    pictures=set()
    outline=[(30,75),(81,91),(59,108),(8,92)]
    for style in ('house','apartments','mall','tower','industrial','civic','wide','sacred'):
        img=Image.new('RGBA',(100,135))
        art(ImageDraw.Draw(img),outline,23,888,style)
        bbox=img.getbbox()
        assert bbox and bbox[3] ==109
        assert img.getpixel((58,81))[3]!=0
        bounds[bbox]+=1
        pictures.add(img.tobytes())
    assert len(pictures)==8
