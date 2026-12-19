# LifeLogRPG

**Turn the roads you walked into a pixel world you can replay.**

LifeLogRPG uses real maps and your diary to generate Tinyworlds-style
oblique pixel street scenes. Download a region, write down where you
went today, confirm the route, and watch your character walk it again.

## What you can do

- **Turn a diary into a route**: enter the places you visited, confirm
  the candidates and the route, then generate a pixel replay.
- **Mix transport modes**: walking, cycling and driving, plus bus and
  rail segments based on offline stop sequences. Long cross-region
  segments use transitions.
- **Keep the details**: record stops and dialogue in the diary, switch
  between panorama and close-up cameras, and replay from local history.
- **Download where you want to go**: the no-preset build bundles no
  maps. First search and download need a network connection; after
  that, generation and replay work offline, with no API key required
  for the main flow.

> Public map data completeness varies by region. Missing places,
> roads, stop sequences or building heights can make scenes or routes
> incomplete. When no reliable route exists, the app says so;
> indicative building heights are not measurements.

## Quick start

There is no Windows download on GitHub Releases yet. If you already
have the portable package:

1. Extract it fully and launch LifeLogRPG.exe. Do not copy the EXE
   alone; the neighbouring untime/ folder is required.
2. Click "download map", search for a place, pick the region and
   range, then download and save.
3. Select a downloaded map and enter a route, for example:
   "Walk from Wumen to Shenwumen."
4. Recognise the places, confirm candidates and route, then generate
   the replay.

## Running from source

Requires Godot 4.7, Python 3 and Node.js 22.15 or newer. See the
[main README](README.md) for full setup, checks and documentation
links, and [docs/FAQ.md](docs/FAQ.md) for common questions.

## Data and credits

Map data (c) [OpenStreetMap contributors](https://www.openstreetmap.org/copyright);
buildings and water supplemented by [Overture Maps](https://docs.overturemaps.org/).
Pixel rendering is based on [Tinyworlds](https://github.com/nihey/tinyworlds).
Each dataset and asset remains under its own licence.
