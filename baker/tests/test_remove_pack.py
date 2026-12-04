import json
from pathlib import Path

import pytest

from baker import download_regions as maps
from baker import launcher_worker


def _save(file, document):
    file.write_text(json.dumps(document,ensure_ascii=False),encoding="utf-8")


@pytest.fixture
def fixture(tmp_path):
    root = tmp_path/"map-packs"
    reg = root/"regions"
    reg.mkdir(parents=True)
    chosen = "pack-0123456789abcd"
    other = "pack-123456789abcde"
    paths = {name:reg/(chosen+name) for name in maps._PACK_SUFFIXES}
    for suffix,path in paths.items():
        path.write_bytes(suffix.encode())
    (reg/(other+".osm.gz")).write_bytes(b"second")
    (reg/"jining.osm.gz").write_bytes(b"preset")
    (reg/(chosen+".not-an-artifact")).write_bytes(b"foreign")
    (root/"place-lookups").mkdir()
    (root/"place-lookups"/"result.json").write_bytes(b"independent")
    replay = tmp_path/"bakes"/"unrelated"/"iso.json"
    replay.parent.mkdir(parents=True)
    replay.write_bytes(b"replay")
    doc = {"schema":1,"regions":[{"city":"测试一区","id":chosen},{"city":"测试二区","id":other}]}
    _save(root/"regions.json",doc)
    return root, chosen, other, paths, replay, doc


def test_archive_only_selected_map_and_known_sidecars_preserves_other_data(fixture):
    root,ident,other,paths,replay,doc = fixture
    assert maps.remove_pack({"area":"测试一区","region_cache":str(root),"pack_id":ident}) == {"deleted_area":"测试一区"}
    archive, = (root/".trash").iterdir()
    assert json.loads((archive/"entry.json").read_text(encoding="utf-8")) == doc["regions"][0]
    for suffix, path in paths.items():
        assert not path.exists() and (archive/path.name).read_bytes() == suffix.encode()
    assert json.loads((root/"regions.json").read_text(encoding="utf-8")) == {"schema":1,"regions":doc["regions"][1:]}
    assert (root/"regions"/(ident+".not-an-artifact")).read_bytes()==b"foreign"
    assert (root/"regions"/"jining.osm.gz").read_bytes()==b"preset"
    assert (root/"regions"/(other+".osm.gz")).read_bytes()==b"second"
    assert (root/"place-lookups"/"result.json").read_bytes()==b"independent"
    assert replay.read_bytes()==b"replay"


@pytest.mark.parametrize("area", ["../测试一区", "杭州", "不存在的地图", "测试一"])
def test_only_exact_registered_non_preset_area_can_be_removed(fixture,area):
    root,_,_,paths,_,_=fixture
    with pytest.raises(ValueError):
        maps.remove_pack({"area":area,"region_cache":str(root)})
    assert all(path.is_file() for path in paths.values()) and not (root/".trash").exists()


def test_stale_identity_and_duplicate_entries_refused(fixture):
    root,ident,_,paths,_,doc=fixture
    request={"area":"测试一区","region_cache":str(root),"pack_id":"pack-00000000000000"}
    with pytest.raises(ValueError,match="登记"):
        maps.remove_pack(request)
    doc["regions"].append({"city":"共享","id":ident})
    _save(root/"regions.json",doc)
    with pytest.raises(ValueError,match="登记"):
        maps.remove_pack({**request,"pack_id":ident})
    assert all(path.is_file() for path in paths.values()) and not (root/".trash").exists()


@pytest.mark.parametrize("location", ["sidecar", "trash", "regions"])
def test_refuse_link_targets_without_mutation(fixture,tmp_path,location):
    root,_,_,paths,_,_=fixture
    external = tmp_path/"outside"
    if location=="sidecar":
        external.write_bytes(b"private")
        suspect = paths[".focus.json"]
        suspect.unlink()
        suspect.symlink_to(external)
    else:
        external.mkdir()
        (external/"sentinel").write_bytes(b"private")
        suspect = root/(".trash" if location=="trash" else "regions")
        if suspect.exists():
            suspect.rename(root/"other")
        suspect.symlink_to(external,target_is_directory=True)
    with pytest.raises(ValueError):
        maps.remove_pack({"area":"测试一区","region_cache":str(root)})
    assert suspect.is_symlink()
    assert (external if location=="sidecar" else external/"sentinel").read_bytes()==b"private"
    assert len(json.loads((root/"regions.json").read_text(encoding="utf-8"))["regions"])==2


def test_failed_registry_write_rolls_back_all_moved_files(fixture,monkeypatch):
    root,_,_,paths,_,doc=fixture
    def fail(*args):
        raise PermissionError("test")
    monkeypatch.setattr(maps,"_atomic",fail)
    with pytest.raises(ValueError,match="原文件未删除"):
        maps.remove_pack({"area":"测试一区","region_cache":str(root)})
    assert all(path.read_bytes()==suffix.encode() for suffix,path in paths.items())
    assert json.loads((root/"regions.json").read_text(encoding="utf-8"))==doc
    assert not list((root/".trash").iterdir())


def test_dispatch_worker_reports_only_selected_map_name(fixture,tmp_path):
    root,_,_,_,_,_=fixture
    req=tmp_path/"request.json"
    _save(req,{"action":"delete_pack","region_cache":str(root),"area":"测试一区"})
    assert launcher_worker.main([str(req)])==0
    assert json.loads((tmp_path/"result.json").read_text(encoding="utf-8")) == {"ok":True,"deleted_area":"测试一区"}
