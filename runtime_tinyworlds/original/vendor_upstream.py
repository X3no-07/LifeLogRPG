"""Rebuild the small runtime closure from a compiled, clean Tinyworlds checkout."""
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

COMMIT="0d48a72688875b9642dca48ea63405f0704e40de"
ENTRY=("scene/build.js","render/scene.js","render/chunk.js","render/bin.js",
       "render/palette.js","cities/tinyphl.js","projection.js")
IMPORT=re.compile(r"""(?:from\s+|import\s*\(?\s*)["'](\.[^"']+)["']""")
HERE=Path(__file__).resolve().parent


def main(root):
    def git(*args):
        return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
    if git("rev-parse","HEAD")!=COMMIT or git("status","--porcelain","--untracked-files=no"):
        raise ValueError("Use a clean Tinyworlds checkout at "+COMMIT)
    original=(root/"tinyworlds-pipeline/dist").resolve()
    assert original.is_dir(), "run npm ci and npm run build at the pinned Tinyworlds pipeline"
    files={}
    def visit(rel):
        if rel in files:return
        p=(original/rel).resolve()
        assert p.is_relative_to(original) and p.is_file(),rel
        data=p.read_bytes()
        files[rel]=data
        # The unchanged upstream city config is rebound only at runtime to an
        # external regional settings module, so its other city imports aren't required.
        if rel=="config.js":return
        for sub in IMPORT.findall(data.decode()):
            visit((p.parent/sub).resolve().relative_to(original).as_posix())
    for rel in ENTRY:visit(rel)
    dst=HERE/"upstream"
    if dst.is_dir():shutil.rmtree(dst)
    for rel,data in sorted(files.items()):
        out=dst/rel
        out.parent.mkdir(parents=True,exist_ok=True)
        out.write_bytes(data)
    shutil.copyfile(root/"LICENSE",dst/"LICENSE")
    (dst/"manifest.json").write_text(json.dumps({"repository":"https://github.com/nihey/tinyworlds",
        "commit":COMMIT,"files":{f:hashlib.sha256(d).hexdigest() for f,d in sorted(files.items())}},
        indent=2)+"\n")
    print(f"Vendored {len(files)} exact compiled Tinyworlds modules")


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())
