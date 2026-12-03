import gzip
import json

from PIL import Image

from baker.regional_showcase import load_surface, prepared_frame, route_key


def test_prepared_scene_is_only_for_the_exact_route(tmp_path):
    entry = {"map_path": str(tmp_path / "jining.osm.gz")}
    route = [(116.5874659, 35.4075172), (116.5868141, 35.4165801)]
    folder = tmp_path / "jining.showcase"
    folder.mkdir()
    data = {"route_key": route_key(route),
            "geo":{"lon0":116.59,"lat0":35.41,"betaDeg":0,"k":0.75,"kz":.918},
            "rect":{"x0":-600,"y0":-440,"w":1440,"h":880}}
    (folder/"atlas.json").write_text(json.dumps(data))
    Image.new("RGBA",(1440,880),"navy").save(folder/"ground.png")
    Image.new("RGBA",(1440,880)).save(folder/"front.png")
    frame=prepared_frame(route, entry)
    assert frame and frame.ground.size==(1440,880) and frame.vertical_pixels_per_metre==.918
    assert prepared_frame(route[::-1],entry) is None


def test_surface_sidecar_filters_unknown_styles(tmp_path):
    data={"version":1,"profile":"jining-showcase","surfaces":[{"kind":"forest"},{"kind":"not-a-style"}]}
    (tmp_path/"sample.scene-surfaces.json.gz").write_bytes(gzip.compress(json.dumps(data).encode()))
    assert load_surface({"map_path":str(tmp_path/"sample.osm.gz")})==[{"kind":"forest"}]
    assert load_surface({"map_path":str(tmp_path/"elsewhere.osm.gz")})==[]
