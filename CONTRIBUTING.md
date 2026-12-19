# Contributing to LifeLogRPG

Thanks for your interest in LifeLogRPG. This project turns real-world
routes and diary entries into replayable pixel-art RPG journeys.

## Before you start

- Read the [README](README.md) for what the project does and how to run it.
- Check [HANDOFF.md](HANDOFF.md) and [docs/ROADMAP.md](docs/ROADMAP.md)
  for current status, known gaps and planned work, so effort is not duplicated.
- For anything larger than a small fix, open an issue first and describe
  the change you have in mind.

## Development setup

You need Godot 4.7, Python 3 and Node.js 22.15 or newer. From the
repository root:

```powershell
python -m pip install Pillow requests pytest shapely duckdb
cd runtime_tinyworlds/original
npm ci --omit=dev
cd ../..
godot --path .
```

## Checks to run before a pull request

```powershell
python -m pytest -q baker/tests/
godot --headless --path . --editor --import --quit
```

## Pull requests

- Keep each pull request to one topic; small merged steps beat big drops.
- Describe what changed, how you verified it, and anything still unverified.
- Map data and rendering depend on public data coverage. If a change only
  works for one region, say so and name the region you tested.
- Do not commit downloaded map packs, generated replays or personal diary
  data. Sample content must be synthetic or clearly licensed.
