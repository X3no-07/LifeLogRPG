"""The production adapter translates map data; street art comes from upstream."""
import json
from shapely.geometry import shape

from baker.original_streets import convert

BBOX = dict(west=120., south=36., east=120.02, north=36.02)
WEST = [[120.,36.],[120.01,36.],[120.01,36.02],[120.,36.02],[120.,36.]]
BLDG = [[120.011,36.011],[120.014,36.011],[120.014,36.014],[120.011,36.011]]
XML = """<osm><node id="1" lon="120.012" lat="36.008"><tag k="natural" v="tree"/></node>
<node id="2" lon="120.012" lat="36.004"/><node id="3" lon="120.018" lat="36.004"/>
<way id="5"><nd ref="2"/><nd ref="3"/><tag k="highway" v="residential"/></way>
<way id="6"><nd ref="2"/><nd ref="3"/><tag k="man_made" v="pier"/></way></osm>"""


def rings(features):
    return [shape(json.loads(f["geo"])) for f in features]


def test_coast_is_dry_land_excluding_only_verified_ocean():
    rows, _ = convert(XML, BBOX, scene_data={"water":[{"type":"ocean","nodes":WEST}]})
    land, = rings([f for f in rows["land"] if f["kind"]=="land"])
    assert land.bounds == (120.01,36.,120.02,36.02)
    assert rows["water"] == []


def test_no_fake_trees_or_streets_are_inserted_by_adapter():
    rows, _ = convert(XML, BBOX, scene_data={})
    assert [f["kind"] for f in rows["land"]] == ["land","tree"]
    assert [f["kind"] for f in rows["segment"]] == ["residential"]
    assert [f["subtype"] for f in rows["infrastructure"]] == ["pier"]


def test_measured_floors_and_overture_attributes_survive_without_fake_height():
    counts={}
    rows, _ = convert(XML, BBOX, scene_data={"buildings":[
        dict(nodes=BLDG,tags={"building:levels":"7"},height_m=74.,floors_known=True,levels=18),
        dict(nodes=BLDG,height_m=49.),
        dict(nodes=BLDG),
        dict(nodes=BLDG,part=True),
    ]}, height_counts=counts)
    measured, supplement, unknown = rows["building"]
    assert measured["height"] is None and measured["floors"] == 7
    assert supplement["height"] == 49 and supplement["floors"] is None
    assert unknown["height"] is unknown["floors"] is None
    assert counts["osm_levels"] == counts["supplement"] == counts["default"] == 1


def test_satellite_layer_is_a_source_polygon_without_old_parcel_paint():
    rows,_=convert(XML,BBOX,scene_data={"water":[{"type":"ocean","nodes":WEST}]},
                   supplemental_surfaces=[{"kind":"forest","nodes":WEST},{"kind":"lawn","nodes":BLDG},
                                          {"kind":"shopfront","nodes":BLDG}])
    assert [f["subtype"] for f in rows["land_cover"]] == ["grass"]
    assert rows["land_use"] == []


def test_canopy_points_stay_in_observed_tree_cover_and_avoid_water_and_buildings():
    from shapely.geometry import Polygon
    extent=[[120.002,36.002],[120.019,36.002],[120.019,36.019],[120.002,36.019],[120.002,36.002]]
    hole=[[120.015,36.003],[120.017,36.003],[120.017,36.007],[120.015,36.007],[120.015,36.003]]
    features=[{"kind":"forest","nodes":extent,"holes":[hole]},{"kind":"meadow","nodes":WEST}]
    data={"water":[{"type":"ocean","nodes":WEST}],"buildings":[{"nodes":BLDG}]}
    a,_=convert(XML,BBOX,scene_data=data,supplemental_surfaces=features)
    b,_=convert(XML,BBOX,scene_data=data,supplemental_surfaces=features)
    assert a==b
    trees=rings([p for p in a["land"] if p.get("tree_source")=="canopy"])
    forest=Polygon(extent,[hole]); sea=Polygon(WEST); roof=Polygon(BLDG)
    assert 8500>len(trees)>50
    assert all(forest.contains(p) and not sea.covers(p) and not roof.covers(p) for p in trees)


def test_only_explicit_tree_row_becomes_a_row_not_road_or_meadow():
    xml=XML.replace("</osm>",'<way id="8"><nd ref="2"/><nd ref="3"/><tag k="natural" v="tree_row"/></way></osm>')
    rows,_=convert(xml,BBOX,scene_data={},supplemental_surfaces=[{"kind":"meadow","nodes":WEST}])
    assert [row["kind"] for row in rows["land"]]==["land","tree","tree_row"]
    assert not any(x.get("tree_source")=="canopy" for x in rows["land"])
