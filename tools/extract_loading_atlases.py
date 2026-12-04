"""Convert the original transit-screens GIFs for Godot's PNG importer."""
from pathlib import Path

from PIL import Image, ImageSequence


def build(directory):
    for source in sorted(Path(directory).glob("*.gif")):
        with Image.open(source) as im:
            assert im.size == (160, 120) and im.n_frames == 6
            atlas = Image.new("RGB", (960, 120), "black")
            for index, frame in enumerate(ImageSequence.Iterator(im)):
                assert frame.info.get("duration") == 120
                atlas.paste(frame.convert("RGB"), (index * 160, 0))
            atlas.save(source.with_name(source.stem + "-frames.png"), optimize=True)


if __name__ == "__main__":
    build(Path(__file__).resolve().parents[1] / "assets" / "transit")
