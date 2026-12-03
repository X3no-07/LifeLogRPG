import math

from baker.desktop_tinyworlds import local_features
from baker.regional_heights import illustrative_height


def shape(width, length, **tags):
    dx = width / (111195 * math.cos(math.radians(36)))
    dy = length / 111195
    nodes = [(120, 36), (120 + dx, 36), (120 + dx, 36 + dy),
             (120, 36 + dy), (120, 36)]
    return {"nodes": nodes, "tags": tags}


def test_inference_is_based_on_use_and_footprint_not_location():
    university = shape(75, 50, building="university")
    small_classroom = shape(18, 19, building="university")
    dorm = shape(42, 25, building="apartments")
    canteen = shape(52, 50, building="yes", amenity="restaurant")
    assert 18 <= illustrative_height(university) <= 24
    assert illustrative_height(university) > illustrative_height(small_classroom)
    assert 16 <= illustrative_height(dorm) <= 20
    assert 10 <= illustrative_height(canteen) <= 15
    for tag in ("yes", "warehouse", "house", "garage"):
        assert illustrative_height(shape(70, 80, building=tag)) is None


def test_real_and_supplemental_height_take_precedence_and_opt_out_still_works():
    records = [
        shape(75, 50, building="university", height="12 m", **{"building:levels": "6"}),
        {**shape(75, 50, building="university", **{"building:levels": "3"}), "height_m": 37},
        {**shape(75, 50, building="university"), "height_m": 16.25, "height_source": "CNBH-10m"},
        {**shape(75, 50, building="university"), "levels": 4, "floors_known": True, "source": "Overture"},
        {**shape(75, 50, building="university"), "levels": 1},
        shape(70, 80, building="warehouse"),
    ]
    got = local_features({"buildings": records}, infer_missing_heights=True)["buildings"]
    assert [(f["height_basis"], f["height"], f["floors"]) for f in got[:4]] == [
        ("osm_height", 12, None), ("osm_levels", None, 3),
        ("supplement", 16.25, None), ("supplement", None, 4)]
    assert got[4]["height_basis"] == "illustrative" and got[4]["height"] >= 18
    assert got[5]["height_basis"] == "default" and got[5]["height"] is None
    classic = local_features({"buildings": records})["buildings"]
    assert classic[4]["height_basis"] == "default" and classic[4]["height"] is None


def test_only_osm_building_parts_with_an_evidenced_height_are_drawn():
    from baker.desktop_tinyworlds import local_features
    footprint=[(120.0,35.0),(120.0003,35.0),(120.0003,35.0003),(120.0,35.0)]
    scene={"buildings":[
        {"nodes":footprint,"part":True,"tags":{"building:part":"yes","height":"42 ft","min_height":"3 m"}},
        {"nodes":footprint,"part":True,"tags":{"building:part":"yes","building:levels":"3"}},
        {"nodes":footprint,"part":True,"tags":{"building:part":"yes"}},
        {"nodes":footprint,"part":True,"tags":{"building:part":"yes","height":"12","min_height":"15"}},
    ]}
    assert not local_features(scene)["buildings"]   # Preserve older fixed and curated packs.
    roofs=local_features(scene,infer_missing_heights=True)["buildings"]
    assert [x["height_basis"] for x in roofs]==["osm_height","osm_levels"]
    assert abs(roofs[0]["height"]-12.8016)<.0001 and roofs[0]["base"]==3
    assert roofs[1]["floors"]==3
