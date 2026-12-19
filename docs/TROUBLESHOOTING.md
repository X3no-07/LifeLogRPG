# Troubleshooting

## The portable build does not start

Extract the whole portable package and launch LifeLogRPG.exe from
inside it. Do not copy the EXE on its own: the untime/ folder next
to it contains required components.

## Map search or download fails

The first search and download need a network connection. Check the
connection, then retry with a smaller region if the download keeps
failing. Once a region shows as downloaded, generation and replay no
longer need the network.

## A place in my diary is not recognised

Place recognition works against the downloaded map. Make sure the
region you downloaded actually covers every place named in the entry,
and prefer full place names over abbreviations. If several candidates
appear, confirm the right one before generating the replay.

## The route looks incomplete or a segment is missing

Roads, paths and transit stop sequences come from public map data.
Where the data has gaps, the route may be partial; when no reliable
route exists the app says so instead of inventing one. Trying a
nearby start or end point often helps.

## Buildings look flat or the wrong height

Building footprints and heights depend on OpenStreetMap and Overture
coverage for that region. Missing height data falls back to indicative
heights, which are not surveyed values.

## Running from source fails

Check the versions first: Godot 4.7, Python 3, Node.js 22.15 or newer.
Re-run the dependency installs from the README, and see
[docs/TESTING.md](TESTING.md) for the automated checks.
