from baker.pin_map import get_pin_map

XML='''<osm><bounds minlon="120" maxlon="120.02" minlat="36" maxlat="36.02"/>
<node id="1" lon="120.001" lat="36.001"/>
<node id="2" lon="120.019" lat="36.019"/>
<node id="3" lon="120.01" lat="36.01"><tag k="name" v="测试亭"/><tag k="tourism" v="attraction"/></node>
<way id="10"><nd ref="1"/><nd ref="2"/><tag k="highway" v="residential"/></way></osm>'''


def test_downloaded_map_preview_marks_only_in_bounds_without_editing_route(tmp_path):
    p=tmp_path/"region.osm"
    p.write_text(XML,encoding="utf-8")
    inside={"action":"local_map","lon":120.01,"lat":36.01,"focus_name":"测试亭"}
    out=get_pin_map("测试地区",p,tmp_path,inside)
    assert out["preview_only"]
    assert out["focus"]=={"name":"测试亭","lon":120.01,"lat":36.01}
    assert p.read_text(encoding="utf-8")==XML
    outside=get_pin_map("测试地区",p,tmp_path,{**inside,"lon":120.2})
    assert outside["focus"]=={}
    picker=get_pin_map("测试地区",p,tmp_path,{**inside,"action":"pin_map"})
    assert not picker["preview_only"]
    assert picker["focus"]=={}
