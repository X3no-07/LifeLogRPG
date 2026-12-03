import pytest

from baker.cli import main
from baker.modes import zero_key_text
from baker.zero_key import plan_diary

FIXTURE = """<osm version="0.6">
 <node id="1" lat="30.24" lon="120.15"><tag k="name" v="甲景点"/><tag k="tourism" v="attraction"/></node>
 <node id="2" lat="30.2404" lon="120.15"/>
 <node id="3" lat="30.2404" lon="120.1504"><tag k="name" v="乙景点"/><tag k="tourism" v="viewpoint"/></node>
 <node id="4" lat="30.2404" lon="120.1508"><tag k="name" v="丙景点"/><tag k="tourism" v="museum"/></node>
 <way id="10"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="4"/><tag k="highway" v="footway"/></way>
 <way id="11"><nd ref="1"/><nd ref="3"/><tag k="highway" v="footway"/><tag k="foot" v="no"/></way>
</osm>"""


def test_diary_order_and_real_edges():
    result = plan_diary("看了甲景点。后来到了乙景点，最后逛了丙景点。", FIXTURE)
    assert [s["name"] for s in result["stops"]] == ["甲景点", "乙景点", "丙景点"]
    assert [p["osm_node"] for p in result["waypoints"]] == [1, 2, 3, 4]
    assert result["api_keys_used"] == 0
    assert [
        p["osm_node"]
        for p in plan_diary("逛了丙景点，然后去甲景点。", FIXTURE)["waypoints"]
    ] == [4, 3, 2, 1]


def test_no_straight_line_fallback_and_missing_nodes():
    for xml in [
        FIXTURE.replace('v="footway"/>', 'v="motorway"/>'),
        FIXTURE.replace('<nd ref="2"/>', '<nd ref="99"/>'),
    ]:
        with pytest.raises(ValueError):
            plan_diary("甲景点、乙景点、丙景点", xml)


def test_offline_mode_outputs_standard_replay_without_network(tmp_path, monkeypatch):
    import json

    def unexpected(*args, **kwargs):
        raise AssertionError(
            "The local OSM extract should not trigger any network call"
        )

    monkeypatch.setattr(zero_key_text.urllib.request, "urlopen", unexpected)
    monkeypatch.setattr(
        "baker.cli.load_config",
        lambda: {"bake": {"output_dir": str(tmp_path), "viewport_grid_w": 48}},
    )
    osm = tmp_path / "cached.osm"
    osm.write_text(FIXTURE, encoding="utf-8")
    code = main(
        [
            "--zero-key",
            "--osm-file",
            str(osm),
            "--text",
            "甲景点然后乙景点，最后丙景点",
            "--name",
            "walk",
            "--target-duration",
            "30",
        ]
    )
    assert code == 0
    out = json.loads((tmp_path / "walk.json").read_text(encoding="utf-8"))
    assert len(out["path"]) == 4
    assert out["path"][-1]["t"] == 30
    assert [s["name"] for s in out["stops"]] == ["甲景点", "乙景点", "丙景点"]
    assert (tmp_path / "walk_map.png").is_file()


def test_zero_key_rejects_vlm_qa():
    with pytest.raises(SystemExit) as caught:
        main(["--zero-key", "--text", "甲景点乙景点", "--qa"])
    assert caught.value.code == 2
