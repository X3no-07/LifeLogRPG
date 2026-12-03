"""Choose an art archetype, never a geocoding or routing classification."""
import math

def footprint_area(nodes):
    if len(nodes)<3:
        return 0
    lon,lat=nodes[0]
    k=111195
    local=[((x-lon)*k*math.cos(math.radians(lat)),(y-lat)*k) for x,y in nodes]
    return abs(sum(x*v-u*y for (x,y),(u,v) in zip(local,local[1:]+local[:1])))/2

def positive(value):
    try:
        value=float(str(value).strip().removesuffix('m').strip())
        return value if math.isfinite(value) and value>0 else 0
    except (ValueError,TypeError):
        return 0

def archetype(feature):
    tags=feature.get('tags') or {}
    kind=str(tags.get('building:use') or tags.get('building') or feature.get('building') or feature.get('class') or '').lower()
    name=str(feature.get('name') or tags.get('name') or '').lower()
    shop=tags.get('shop')
    area=footprint_area(feature.get('nodes') or [])
    floors=positive(tags.get('building:levels') or feature.get('levels'))
    h=positive(tags.get('height')) or positive(feature.get('height_m'))
    levels=max(floors,h/3 if h else 0)
    if shop=='mall' or ('万达广场' in name and kind in {'commercial','retail','yes',''}):
        return 'mall'
    if kind in {'warehouse','industrial','manufacture','hangar','factory'}:
        return 'industrial'
    if kind in {'church','cathedral','temple','mosque','synagogue','chapel','shrine'} or tags.get('amenity')=='place_of_worship':
        return 'sacred'
    if kind in {'stadium','grandstand','sports_hall','sports_centre','school','civic','museum','hospital','public','government','university','college','train_station'} or tags.get('amenity') in {'school','university','hospital','townhall','library'} or tags.get('tourism')=='museum':
        return 'civic'
    if kind in {'office','hotel'} or tags.get('office') or tags.get('tourism')=='hotel':
        return 'tower'
    if kind in {'retail','commercial','supermarket','kiosk','shop'} or shop not in {None,'','no'}:
        return 'mall' if area>=1400 and levels<=8 else ('tower' if levels>=9 else 'shop')
    if kind in {'house','detached','semidetached_house','terrace','bungalow','hut','cabin'}:
        return 'house'
    if kind in {'apartments','dormitory','residential'}:
        return 'house' if kind=='residential' and 0<area<180 and levels<3 else 'apartments'
    if levels>=9:
        return 'tower'
    if area>=1400:
        return 'wide' # no evidence that it is a shop or warehouse
    if levels>=3.3 or (levels>=2.6 and area>=260):
        return 'apartments'
    if 0<area<=190 and levels<=2.7:
        return 'house'
    return 'generic'
