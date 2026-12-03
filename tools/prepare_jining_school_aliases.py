"""Install the reviewed Jining school names into the portable map registry."""
import argparse
import json
from pathlib import Path


def install(registry):
    data=json.loads(registry.read_text(encoding="utf-8-sig"))
    entry=next(entry for entry in data["regions"] if entry["id"]=="jining-schools")
    full="济宁学院附属中学"
    entry["example_aliases"]={
        full+"总校（太白路）":"总校附近太白路",
        full+"总校(太白路)":"总校附近太白路",
        full+"总校":"总校附近太白路",
        full+"红星校区":"红星校区附近府河西街",
        full+"（红星校区）":"红星校区附近府河西街",
        full+"(红星校区)":"红星校区附近府河西街",
    }
    registry.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry",type=Path)
    install(parser.parse_args().registry)
