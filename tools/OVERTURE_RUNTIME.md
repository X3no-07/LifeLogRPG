# Required Overture layer for newly downloaded maps

The launcher's `download_pack` worker now pulls both OpenStreetMap (routing and
map names) and Overture (supplemental building footprints). No example map or
provider archive is preinstalled. A valid zero-addition clip is a success; a
network/runtime/provider failure does not register a new map. An existing map
is kept, and pressing download again can add its missing layer. On refresh,
the same validated coverage and cached clip are used offline.

The worker discovers the release from the official Overture STAC catalog,
selects GeoParquet files by the STAC spatial index, then issues bounded
bbox-filtered HTTPS range reads. It clips geometries, removes overlaps with
locally mapped OSM buildings, and persists the result as the same sibling
`pack-….overture-buildings.json.gz` used in replay. Missing Overture heights
or floor counts stay null. Supplemental shapes never modify the OSM road
network. Runtime metadata includes Overture release and origin datasets.

## Distribution prerequisites (Windows x64, embedded Python 3.12)

Install only the wheels for `duckdb==2.0.1`, `shapely==2.2.0`,
`numpy==2.4.6` into `runtime/python/Lib/site-packages`. Include wheel license
notices, and extract DuckDB's matching official signed extension from
[extensions.duckdb.org](https://extensions.duckdb.org/v2.0.1/windows_amd64/httpfs.duckdb_extension.gz)
to `runtime/duckdb/httpfs.duckdb_extension`. There is no runtime extension
installation or requirement for clients to install Python. PyInstaller builds
(if used) instead put the extension in `overture_runtime/` inside their bundle.
DuckDB's spatial extension and PyArrow are not required.

For developing from source using your normal Python environment, install the
listed wheels and run `python -c "import duckdb; duckdb.execute(\"SET custom_extension_repository='https://extensions.duckdb.org'; INSTALL httpfs\")"`
once, or install the matching signed platform extension beside the project as
`duckdb/httpfs.duckdb_extension`. Then use the normal worker invocation:
`python -m baker.launcher_worker /absolute/path/to/request.json`.
