import json

import pytest
from baker.overture_region import _validated_urls, build_layer, pack_layer

pytest.importorskip("shapely")
RELEASE="2026-11-18.0"
BBOX=(108.94,34.25,108.96,34.27)
XML=b'''<osm version="0.6">
<node id="1" lon="108.941" lat="34.251"/><node id="2" lon="108.944" lat="34.251"/>
<node id="3" lon="108.944" lat="34.254"/><node id="4" lon="108.941" lat="34.254"/>
<way id="12"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="4"/><nd ref="1"/><tag k="building" v="yes"/>
<tag k="height" v="9"/></way></osm>'''


def item(ident,x,y,**extras):
    return {"id":ident,"geometry":{"type":"Polygon",
            "coordinates":[[[x,y],[x+.003,y],[x+.003,y+.003],[x,y+.003],[x,y]]]},**extras}


def test_geometry_overlay_clips_deduplicates_and_never_invents_height():
    doc=build_layer(XML,BBOX,RELEASE,[
        item("duplicate-of-osm",108.9411,34.2511,height=30),
        item("new-footprint",108.959,34.254,datasets=["OpenStreetMap"]),
        item("duplicate",108.959,34.254),
        item("valid-height",108.95,34.26,height=17.5,num_floors=4),
        item("invalid-height",108.95,34.265,height=float("nan"),num_floors=3.2)])
    assert doc["stats"]=={"candidate_footprints":5,"new_footprints":3,"with_height_or_floors":1}
    assert doc["height_updates"]=={}
    added=doc["additions"][0]
    assert max(x for x,_ in added["nodes"])==108.96
    assert added["height_m"] is None and added["levels"] is None
    assert doc["additions"][1]["height_m"]==17.5
    assert doc["additions"][2]["height_m"] is None and doc["additions"][2]["levels"] is None
    assert pack_layer(doc,BBOX)


def test_urls_cannot_escape_official_catalogue():
    prefix=f"https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/release/{RELEASE}/theme=buildings/type=building/"
    assert _validated_urls([(prefix+"part-1.parquet",)],RELEASE)==[prefix+"part-1.parquet"]
    with pytest.raises(ValueError):
        _validated_urls([(prefix+"../../other.parquet",)],RELEASE)
    with pytest.raises(ValueError):
        _validated_urls([("https://example.com/part-1.parquet",)],RELEASE)


def test_catalog_bbox_and_parquet_column_contract(monkeypatch,tmp_path):
    duckdb=pytest.importorskip("duckdb")
    from shapely.geometry import box
    from baker import overture_region as o

    index=tmp_path/"collections.parquet"
    local=tmp_path/"test_buildings.parquet"
    url=(f"https://{o.HOST}/release/{RELEASE}/theme=buildings/type=building/part-1.parquet")
    c=duckdb.connect()
    border={k:v for k,v in zip(("xmin","ymin","xmax","ymax"),BBOX)}
    c.execute("CREATE TABLE stac AS SELECT 'building' AS collection, {'aws':{'href':?}} AS assets, ? AS bbox",
              [url,border])
    c.execute(f"COPY stac TO '{index.as_posix()}'")
    inside=box(108.95,34.26,108.951,34.261).wkb
    c.execute("CREATE TABLE buildings AS SELECT 'b123' AS id, ? AS geometry, NULL::FLOAT AS height, "
              "NULL::INTEGER AS num_floors, {'primary':'demo'} AS names, "
              "[{'dataset':'test'}] AS sources, ? AS bbox",[inside,border])
    c.execute(f"COPY buildings TO '{local.as_posix()}'")
    c.close()
    download={f"{o.CATALOG}/catalog.json":json.dumps({"latest":RELEASE}).encode(),
              f"{o.CATALOG}/{RELEASE}/collections.parquet":index.read_bytes()}
    monkeypatch.setattr(o,"_get",lambda target,_:download[target])
    monkeypatch.setattr(o,"_connection",lambda:duckdb.connect())
    filtered=[]
    def candidate(rows,release):
        assert release==RELEASE
        filtered.extend(rows)
        return [str(local)] if rows else []
    monkeypatch.setattr(o,"_validated_urls",candidate)
    release,rows=o.source_rows(BBOX)
    assert release==RELEASE and len(rows)==1 and filtered==[(url,)]
    assert rows[0]=={"id":"b123","wkb":inside,"height":None,"num_floors":None,
                     "name":"demo","datasets":["test"]}
    assert o.source_rows((100,34,100.02,34.02))==(RELEASE,[])
