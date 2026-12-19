# Frequently asked questions

## Do I need an API key?

No. The main flow does not require an API key. Searching for and
downloading a map region needs a network connection the first time;
after the map and runtime components are prepared, generation and
replay work offline.

## Why does my street or building look wrong?

LifeLogRPG renders from public map data (OpenStreetMap, Overture and
related sources). Coverage varies a lot by region: missing roads,
buildings, bus stop sequences or building heights all show up as gaps
or approximations in the replay. Indicative building heights are not
measurements.

## Which transport modes are supported?

Walking, cycling and driving routes are supported. Bus and rail
segments rely on the stop sequences present in the downloaded map
data and do not provide live timetables. Long cross-region segments
use transitions.

## Can I replay a trip without downloading a map first?

No. The no-preset build does not bundle maps. Download the region you
want, write the diary entry, confirm the candidate places and route,
then generate the replay.

## Where is my diary data stored?

Diary entries, downloaded maps and replay history stay on your own
machine. Nothing in the main flow uploads your diary.
