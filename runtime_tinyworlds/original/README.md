# Tinyworlds 原版像素画法

The files in `upstream/` are the small, unmodified compiled dependency closure
from [Tinyworlds 0d48a72](https://github.com/nihey/tinyworlds/tree/0d48a72688875b9642dca48ea63405f0704e40de),
with its MIT license and a SHA-256 manifest. LifeLog disables the Philadelphia rule that plants street trees without map evidence. It passes mapped tree points, tree rows, and illustrative locations restricted to mapped woods or WorldCover tree-cover polygons. The application passes real regional
geometry through the original scene builder: roads and line paint rules, decks,
tree sprites and mapped-row spacing, terrain categories, building/extrusion/facade defaults,
palette and light/shadow behavior all come from upstream. Philadelphia-specific
landmark overrides are disabled rather than applying American landmark
identities to Chinese locations. `region_config.mjs` provides only the new
geographic window, projection and those regional boundaries.

## Offline runtime assembly

- Node **22.15 or newer** (recommended 24).
- `npm ci --omit=dev` *here*, on the target platform or using an explicit npm
  platform/arch during release assembly. Keep its dependencies beside this
  adapter. The lock pins the same `@duckdb/node-api` as the upstream build.
- Place official signed DuckDB **v2.0.0** spatial extension (after gzip
  decompression) in `extensions/spatial.duckdb_extension` here. For Windows x64:
  [official binary](https://extensions.duckdb.org/v2.0.0/windows_amd64/spatial.duckdb_extension.gz).
  For Linux x64:
  [official binary](https://extensions.duckdb.org/v2.0.0/linux_amd64/spatial.duckdb_extension.gz).
  Those packages and platform-specific binaries belong in the release runtime,
  not Git. Do not replace the existing Python application's separate DuckDB
  dependency with this one or allow unsigned extensions.
- Keep the original Node entrypoint, assets, and projection tests together.

The adapter does not fetch artwork or data. It converts supplied, already cached
layers to local Parquet, substitutes a signed local `LOAD` for upstream's one
extension-install bootstrap, and builds shaded art in a temporary directory. Its regional inputs and configuration do not modify the upstream source files. Source
attribution for the artwork remains the geometry providers used for the
particular region; the bundled algorithms themselves are Tinyworlds MIT.

```sh
node render.mjs /absolute/region-job.json /absolute/output
```

The job provides `{geo:{lon0,lat0,betaDeg,k},rect:{x0,y0,w,h},bounds:[west,south,east,north],layers:{...}}`.
The layer properties match `tools/tinyworlds_regions/osm_scene_layers.py`:
`building`, `building_part`, `segment`, `water`, `land`, `land_use`,
`land_cover`, and `infrastructure`, with GeoJSON geometry as the `geo` string.
Output: dimensions and camera metadata in `scene.json`, raw little-endian RGBA
arrays in `ground.rgba` and `front.rgba`. Main source files also expose
`prepareScene(job,workDir)` for an integration wanting the original scene arrays
and its own elevation/replay composition. Use one subprocess for each region.

## Reproduce the source extraction

Check out the linked exact commit in a separate clean tree. In its
`tinyworlds-pipeline`: run its `npm ci` and `npm run build`. Then run
`python vendor_upstream.py /path/to/that/tinyworlds` from this repository.
`node --test original_smoke.test.mjs` runs self-contained tests of the
runtime contract. The fixture test requires the signed spatial extension and
Node's platform-specific DuckDB runtime.
