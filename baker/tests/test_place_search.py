import gzip

from baker.download_regions import bbox_at
from baker.place_search import find_places, local_places, save_focus
from baker.route_review import open_index
from baker.zero_key import plan_diary


def test_photon_explicit_search_returns_related_campuses_and_safe_bounds(tmp_path, monkeypatch):
    from baker import place_search as p
    calls = []
    def reply(url, params):
        calls.append((url, params))
        return {"features": [
            {"geometry": {"type": "Point", "coordinates": [120.02, 35.77]}, "properties": {
                "name": "大学出版社", "city": "青岛市", "osm_type": "N", "osm_id": 1, "countrycode": "CN"}},
            {"geometry": {"type": "Point", "coordinates": [120.02, 35.77]}, "properties": {
                "name": "大学(西校区)", "district": "西海岸新区", "osm_type": "R", "osm_id": 22,
                "countrycode": "CN", "extent": [120.01, 35.775, 120.03, 35.766]}},
            {"geometry": {"type": "Point", "coordinates": [120.02, 35.77]}, "properties": {
                "name": "大学(异常)", "osm_type": "R", "osm_id": "1?bad", "countrycode": "TT"}},
        ]}
    monkeypatch.setattr(p, "_query_json", reply)
    response = find_places("大学", tmp_path)
    selected = response["candidates"][0]
    assert selected["name"] == "大学(西校区)" and selected["district"] == "西海岸新区"
    assert selected["osm_id"] == "22" and selected["radius"] == 1.2
    bounds = bbox_at(selected["lon"], selected["lat"], selected["radius"])
    assert bounds[0] < 120.01 and bounds[2] > 120.03
    assert len(response["candidates"]) == 2 and not response["cached"]
    assert find_places("大学", tmp_path)["cached"]
    assert calls == [(p.PHOTON, {"q": "大学", "limit": 40})]


def test_search_falls_back_once_on_explicit_submitted_query(tmp_path, monkeypatch):
    from baker import place_search as p
    calls = []
    def reply(url, params):
        calls.append((url, params))
        if url == p.PHOTON:
            return {"features": []}
        assert params["q"] == "高校"
        return [{"lat": "35.77", "lon": "120.02", "name": "高校", "osm_type": "relation", "osm_id": 2,
                  "boundingbox": ["35.769", "35.775", "120.01", "120.03"],
                  "address": {"city": "青岛市", "country_code": "cn"}}]
    monkeypatch.setattr(p, "_query_json", reply)
    item = find_places("高校", tmp_path)["candidates"][0]
    assert item["extent"] == [120.01, 35.769, 120.03, 35.775]
    assert item["provider"] == "Nominatim / OSM"
    assert [url for url, _ in calls] == [p.PHOTON, p.NOMINATIM]


def test_downloaded_map_suggestions_use_real_polygon_and_stay_routable(tmp_path):
    xml = b'''<osm><bounds minlon="120.0" minlat="35.7" maxlon="120.2" maxlat="35.9" />
      <node id="1" lon="120.0100" lat="35.7100" />
      <node id="2" lon="120.0400" lat="35.7100" />
      <node id="3" lon="120.0400" lat="35.7400" />
      <node id="4" lon="120.0100" lat="35.7400" />
      <node id="5" lon="120.0200" lat="35.7200"><tag k="name" v="Canteen"/><tag k="amenity" v="restaurant"/></node>
      <node id="6" lon="120.0300" lat="35.7200"><tag k="name" v="Square"/><tag k="place" v="square"/></node>
      <node id="7" lon="120.0500" lat="35.7200"><tag k="name" v="Outside"/><tag k="amenity" v="restaurant"/></node>
      <way id="30"><nd ref="1"/><nd ref="2"/><nd ref="3"/></way>
      <way id="31"><nd ref="3"/><nd ref="4"/><nd ref="1"/></way>
      <way id="40"><nd ref="5"/><nd ref="6"/><nd ref="7"/><tag k="highway" v="footway"/></way>
      <relation id="50"><member type="way" ref="30" role="outer"/><member type="way" ref="31" role="outer"/><tag k="type" v="multipolygon"/><tag k="name" v="Campus"/><tag k="amenity" v="university"/></relation>
    </osm>'''
    ident = "pack-0123456789abcd"
    map_path = tmp_path / "regions" / (ident + ".osm.gz")
    map_path.parent.mkdir()
    map_path.write_bytes(gzip.compress(xml))
    save_focus(tmp_path, {"id": ident}, {"osm_type": "relation", "osm_id": "50"})
    with open_index(map_path) as index:
        out = local_places(index, map_path)
        by_name = {p["name"]: p for p in out["places"]}
        assert out["bounded"]
        assert by_name["Canteen"]["scope"] != "附近" and by_name["Square"]["scope"] != "附近"
        assert by_name["Outside"]["scope"] == "附近"
        selected = index.select([by_name["Canteen"], by_name["Square"]])
        assert plan_diary("从Canteen步行到Square。", xml.decode("utf-8"), matched=selected)["total_m"] > 800


def test_candidate_labels_distinguish_station_and_park():
    from baker.place_search import _type_label
    assert _type_label({"osm_key":"railway","osm_value":"station"})=="车站"
    assert _type_label({"osm_key":"leisure","osm_value":"park"})=="公园"
    assert _type_label({"category":"amenity","type":"university"})=="大学"


def test_nature_suggestions_keep_offline_feature_ids_and_bounds(tmp_path):
    xml = b"""<osm><bounds minlon="120.00" minlat="35.70" maxlon="120.05" maxlat="35.75"/>
      <node id="1" lon="120.01" lat="35.71"/>
      <node id="2" lon="120.03" lat="35.71"/>
      <node id="3" lon="120.03" lat="35.73"/>
      <node id="4" lon="120.01" lat="35.73"/>
      <node id="5" lon="120.02" lat="35.72"><tag k="name" v="Summit"/><tag k="natural" v="peak"/></node>
      <node id="6" lon="120.025" lat="35.725"><tag k="name" v="Restaurant"/><tag k="amenity" v="restaurant"/></node>
      <node id="7" lon="120.04" lat="35.735"><tag k="name:zh" v="Island"/><tag k="place" v="island"/></node>
      <node id="8" lon="120.06" lat="35.74"><tag k="name" v="Outside peak"/><tag k="natural" v="peak"/></node>
      <node id="9" lon="120.03" lat="35.74"><tag k="natural" v="peak"/></node>
      <way id="10"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="4"/><nd ref="1"/>
        <tag k="name" v="Campus"/><tag k="amenity" v="university"/></way>
      <way id="11"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="4"/><nd ref="1"/>
        <tag k="name" v="Lake"/><tag k="natural" v="water"/><tag k="water" v="lake"/></way>
      <relation id="20"><member type="node" ref="7" role="island"/>
        <tag k="name" v="Islands"/><tag k="place" v="archipelago"/></relation>
      <relation id="21"><member type="way" ref="11" role="outer"/>
        <tag k="name" v="Park"/><tag k="leisure" v="park"/></relation>
      <relation id="22"><member type="relation" ref="20" role="island"/>
        <tag k="name" v="Nested islands"/><tag k="place" v="archipelago"/></relation>
    </osm>"""
    ident = "pack-0123456789abcd"
    map_path = tmp_path / "regions" / (ident + ".osm.gz")
    map_path.parent.mkdir()
    map_path.write_bytes(gzip.compress(xml))
    save_focus(tmp_path, {"id": ident}, {"osm_type": "way", "osm_id": "10"})
    with open_index(map_path) as index:
        data = local_places(index, map_path)
        places = data["places"]
        by_name = {p["name"]: p for p in places}
        assert data["bounded"]
        assert [p["name"] for p in places if p["featured_nature"]] == [p["name"] for p in places[:6]]
        assert by_name["Summit"]["scope"] == "校内/边界内" and by_name["Summit"]["category_label"] == "山峰"
        assert by_name["Islands"]["scope"] == "附近" and by_name["Islands"]["category_label"] == "群岛"
        assert by_name["Nested islands"]["osm"] == "22"
        assert by_name["Lake"]["category"] == "lake" and by_name["Park"]["kind"] == "relation"
        assert "Outside peak" not in by_name and all(p["osm"] != "9" for p in places)
        assert index.search("Islands")[0]["osm"] == "20"
        selected = index.select([by_name["Lake"], by_name["Islands"]])
        assert [(data[1], data[2]) for _, data in selected] == [("way", 11), ("relation", 20)]


def test_nature_suggestions_never_claim_download_bounds_without_metadata(tmp_path):
    path = tmp_path / "unknown.osm"
    path.write_text("""<osm><node id="7" lon="120.04" lat="35.735">
        <tag k="name" v="Bay"/><tag k="natural" v="bay"/></node></osm>""")
    with open_index(path) as index:
        assert local_places(index, path) == {"places": [], "bounded": False}
        assert index.search("Bay")[0]["category"] == "bay"


def test_bounded_overpass_query_captures_named_natural_geometry_only():
    from baker.download_regions import build_query

    bbox = "(35.7,120.0,35.75,120.05)"
    query = build_query((120.0, 35.7, 120.05, 35.75))
    named = '[~"^name(:zh(-Hans)?)?$"~"."]'
    for tag, value in (("place", "archipelago"), ("natural", "peak"), ("leisure", "nature_reserve"),
                       ("boundary", "national_park")):
        assert any(line.startswith(f'nwr["{tag}"') and value in line and named in line and bbox in line
                   for line in query.splitlines())
    assert ".geometry >>" in query


def _hit(name, city, ident, lon=120.37, lat=36.067):
    return {"geometry":{"type":"Point","coordinates":[lon,lat]},
            "properties":{"name":name,"city":city,"osm_type":"W","osm_id":ident,
                          "osm_key":"shop","osm_value":"mall","countrycode":"CN"}}


def test_inline_region_qualifier_excludes_other_cities(tmp_path, monkeypatch):
    from baker import place_search as p
    def reply(url,params):
        assert params["q"]=="青岛 万象城"
        return {"features":[_hit("万象城","武汉市",1),_hit("万象城","青岛市",2)]}
    monkeypatch.setattr(p,"_query_json",reply)
    r=p.find_places("青岛　万象城",tmp_path)
    assert r["search_region"]=="青岛"
    assert [(c["osm_id"],c["search_region"],c["type_label"]) for c in r["candidates"]]==[
        ("2","青岛市","购物中心")]


def test_scope_field_applies_to_short_keyword_and_cache_isolated(tmp_path, monkeypatch):
    from baker import place_search as p
    calls=[]
    def reply(url,params):
        calls.append(params["q"])
        city=params["q"].split()[0]
        return {"features":[_hit("万象城",city,7)]}
    monkeypatch.setattr(p,"_query_json",reply)
    for city in ("青岛市","武汉市"):
        r=p.find_places("万象",tmp_path,city)
        assert r["candidates"][0]["search_region"]==city
        assert p.find_places("万象",tmp_path,city)["cached"]
    assert calls==["青岛市 万象","武汉市 万象"]


def test_active_legacy_map_bias_prefers_nearer_name_without_region(tmp_path,monkeypatch):
    from baker import place_search as p
    def reply(url,params):
        assert params["q"]=="万象" and params["lon"]==120.372 and params["lat"]==36.067
        return {"features":[_hit("万象城","武汉市",1,114.29,30.55),_hit("万象城","青岛市",2)]}
    monkeypatch.setattr(p,"_query_json",reply)
    r=p.find_places("万象",tmp_path,center=[120.3723,36.0671])
    assert [c["osm_id"] for c in r["candidates"]]==["2","1"]


def test_region_falls_back_when_first_provider_only_returns_wrong_city(tmp_path,monkeypatch):
    from baker import place_search as p
    calls=[]
    def reply(url,params):
        calls.append(url)
        if url==p.PHOTON:
            return {"features":[_hit("鼓楼","南京市",1)]}
        return [{"lat":"34.26","lon":"108.94","name":"鼓楼","osm_type":"way","osm_id":8,
                 "address":{"city":"西安市","country_code":"cn"}}]
    monkeypatch.setattr(p,"_query_json",reply)
    assert [d["osm_id"] for d in p.find_places("西安 鼓楼",tmp_path)["candidates"]]==["8"]
    assert calls==[p.PHOTON,p.NOMINATIM]


def test_region_keyword_parser_handles_spaced_prefixed_and_nationwide():
    from baker.place_search import search_terms
    assert search_terms("青岛万象城","青岛市")==("青岛市","万象城")
    assert search_terms("青岛 万象城","上海市")==("青岛","万象城")
    assert search_terms("万象","全国")==("","万象")
    assert search_terms("The Mix City","青岛市")==("青岛市","The Mix City")


def test_map_region_uses_verified_focus_or_address_hierarchy(tmp_path):
    from baker.place_search import region_for_map
    xml='<osm><node id="7" lon="120.04" lat="35.735"><tag k="addr:city" v="青岛市"/></node></osm>'
    map_id="pack-0123456789abcd"
    source=tmp_path/"regions"/(map_id+".osm.gz")
    source.parent.mkdir()
    source.write_bytes(gzip.compress(xml.encode()))
    with open_index(source) as index:
        assert region_for_map(index,source)=="青岛市"
        save_focus(tmp_path,{"id":map_id},{"search_region":"青岛市市南区"})
        assert region_for_map(index,source)=="青岛市市南区"
        save_focus(tmp_path,{"id":map_id},{"osm_type":"way","osm_id":"151"})
        assert region_for_map(index,source)=="青岛市市南区"


def test_whole_local_index_can_find_non_featured_place(tmp_path):
    xml='<osm><bounds minlon="120" minlat="35" maxlon="121" maxlat="36"/>'+''.join(
        f'<node id="{i}" lon="120.5" lat="35.5"><tag k="name" v="山峰{i}"/><tag k="natural" v="peak"/></node>'
        for i in range(1,330))+'<node id="500" lon="120.5" lat="35.5"><tag k="name" v="万象城"/><tag k="shop" v="mall"/></node></osm>'
    source=tmp_path/"area.osm"
    source.write_text(xml,encoding="utf-8")
    with open_index(source) as index:
        assert all(row["name"]!="万象城" for row in local_places(index,source)["places"])
        assert any(row["name"]=="万象城" for row in local_places(index,source,whole_index=True)["places"])


def test_short_keyword_retries_with_geographic_bias_when_provider_rejects(tmp_path, monkeypatch):
    from baker import place_search as p
    queries=[]
    def reply(url,params):
        queries.append(params["q"])
        matches = [_hit("万象","重庆市",1,106.23,29.22),_hit("万象城","青岛市",2)] if "lon" in params else []
        return {"features":matches}
    monkeypatch.setattr(p,"_query_json",reply)
    r=p.find_places("万象",tmp_path,"青岛市",[120.374,36.067])
    assert queries==["青岛市 万象","万象"]
    assert [c["osm_id"] for c in r["candidates"]]==["2"]


def test_inferred_non_region_prefix_keeps_literal_campus_text(tmp_path, monkeypatch):
    from baker import place_search as p
    calls=[]
    def reply(url,params):
        calls.append((url,params["q"],"lon" in params))
        if url==p.NOMINATIM:
            return [{"lat":35.77,"lon":120.02,"name":"中国海洋大学西海岸校区","osm_type":"relation","osm_id":22,
                     "address":{"city":"青岛市","country_code":"cn"}}]
        return {"features":[_hit("中国海洋大学西海岸校区","青岛市",22)]}
    monkeypatch.setattr(p,"_query_json",reply)
    r=p.find_places("中国海洋大学 西海岸校区",tmp_path)
    assert r["candidates"][0]["osm_id"]=="22" and r["search_region"]==""
    cached=p.find_places("中国海洋大学 西海岸校区",tmp_path)
    assert cached["cached"] and cached["search_region"]==""


def test_explicit_region_and_short_keyword_work_on_blank_install(tmp_path, monkeypatch):
    from baker import place_search as p
    calls=[]
    def reply(url,params):
        q=params["q"]
        calls.append(q)
        if q=="青岛":
            found=_hit("青岛市","青岛市",50)
            found["properties"].update(osm_key="place",osm_value="city")
            return {"features":[found]}
        if q=="万象":
            assert params["lon"]==120.37
            return {"features":[_hit("万象城","青岛市",2),_hit("万象城","武汉市",1)]}
        return {"features":[]}
    monkeypatch.setattr(p,"_query_json",reply)
    assert [c["osm_id"] for c in p.find_places("万象",tmp_path,"青岛")["candidates"]]==["2"]
    assert calls==["青岛 万象","青岛","万象"]
