"""Exercise the documented example CLIs, including their original paths."""

import gzip
import json
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = [
    "prepare_jining_school_aliases.py",
    "install_jining_schools_pack.py",
    "prepare_jining_showcase.py",
    "prepare_laoshan_example.py",
]


@pytest.fixture(params=["tools", "tools/examples"], ids=["legacy", "grouped"])
def location(request):
    return request.param


def run_tool(location, name, *args):
    return subprocess.run(
        [sys.executable, str(ROOT / location / name), *map(str, args)],
        cwd=ROOT, capture_output=True, text=True, timeout=30,
    )


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_help_is_available(location, name):
    result = run_tool(location, name, "--help")
    assert result.returncode == 0, result.stderr
    assert "usage:" in result.stdout.lower()


def test_jining_alias_cli_updates_only_the_example_entry(location, tmp_path):
    registry = tmp_path / "regions.json"
    registry.write_text(json.dumps({"regions": [
        {"id": "jining-schools", "city": "济宁两校区"},
        {"id": "other", "city": "保留"},
    ]}, ensure_ascii=False), encoding="utf-8")
    result = run_tool(location, "prepare_jining_school_aliases.py", registry)
    assert result.returncode == 0, result.stderr
    entries = json.loads(registry.read_text(encoding="utf-8"))["regions"]
    assert entries[0]["example_aliases"]["济宁学院附属中学红星校区"] == "红星校区附近府河西街"
    assert entries[1] == {"id": "other", "city": "保留"}


def test_jining_sample_cli_installs_valid_fixture(location, tmp_path):
    osm = b'<osm><bounds minlon="116.5" minlat="35.3" maxlon="116.7" maxlat="35.5"/></osm>'
    overlay = {"version": 1, "additions": [{"id": "fixture"}], "estimated_height_layer": True}
    (tmp_path / "jining.osm.gz").write_bytes(gzip.compress(osm))
    (tmp_path / "jining-overture-buildings.json.gz").write_bytes(
        gzip.compress(json.dumps(overlay).encode("utf-8"))
    )
    result = run_tool(location, "install_jining_schools_pack.py", tmp_path)
    assert result.returncode == 0, result.stderr
    entry = json.loads((tmp_path / "regions.json").read_text(encoding="utf-8"))["regions"][0]
    assert entry["id"] == "jining-schools"
    assert len(entry["example_pins"]) == 2
    assert gzip.decompress((tmp_path / "regions/jining-schools.osm.gz").read_bytes()) == osm
    assert json.loads(gzip.decompress((tmp_path / "regions/jining-schools.overture-buildings.json.gz").read_bytes())) == overlay


def test_laoshan_cli_reports_missing_local_input(location, tmp_path):
    result = run_tool(
        location, "prepare_laoshan_example.py", "--data", tmp_path,
        "--osm", tmp_path / "missing.osm", "--no-satellite",
    )
    assert result.returncode != 0
    assert "崂山示例未能准备" in result.stderr
