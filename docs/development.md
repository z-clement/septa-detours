# Development

Every command, with what it reads and writes, and how to check a change.
Run everything from the repo root: default paths are relative to it.

## Setup

What you need and how to clone: the README's
["Running it locally"](../README.md#running-it-locally).
`uv sync` installs the package, its dependencies, the dev tools and the
`septa-detours` command. `uv run septa-detours <command> --help` shows a
command's options; `python -m septa_detours.<command>` does the same
thing.

## Reference data

Needed before the pipeline runs. `ingest gtfs` skips a release it
already has, so it's cheap to run again; the street cache rarely needs
rebuilding.

- **`septa-detours ingest gtfs`**: reads GitHub's release list for
  [septadev/GTFS](https://github.com/septadev/GTFS); writes each release
  in effect yesterday, today or tomorrow (New York's dates; two around a
  changeover) to `data/raw/gtfs/gtfs_public-<tag>.zip`, unless it's
  already saved there, and prints one line per release. Set
  `GITHUB_TOKEN` to lift GitHub's limit of 60 API requests an hour.
- **`septa-detours gtfs unpack [release_zip]`**: reads the saved release
  in effect on New York's date (or the one given), so one saved ahead of
  its start waits; replaces `data/gtfs/{bus,rail}/` with the
  tables the loaders read (`TABLE_SCHEMAS` in `gtfs/load.py`, the bus
  feed's 133 MB `stop_times.txt` among them); the rest stay in the zip.
- **`septa-detours gtfs check`**: reads each feed's `feed_info.txt`;
  prints its end date, or a `::warning::` line when it ends within 14
  days of New York's date or has ended. Always exits 0.
- **`septa-detours ingest osm`**: downloads Geofabrik's Pennsylvania, New
  Jersey and Delaware extracts (about 540 MB) to
  `data/raw/osm/<region>-<YYMMDD>.osm.pbf`, with a progress line every
  50 MB on stderr; skips an extract already saved there with Geofabrik's
  MD5.
- **`septa-detours streets`**: reads the newest extract of each region
  and both feeds' stops; writes `data/processed/streets.parquet`, the
  streets in the box around SEPTA's stops plus 2 km. About 30 s and
  1.2 GB of RAM.

Instead of building the street cache, you can download the one the
hosted site uses:

```sh
mkdir -p data/processed && curl -fL -o data/processed/streets.parquet \
  https://github.com/z-clement/septa-detours/releases/download/reference/streets.parquet
```

## The pipeline

- **`septa-detours ingest`**: reads SEPTA's alerts API; writes
  `data/raw/alerts/<UTC stamp>.json`, the response untouched.
- **`septa-detours match [snapshot]`**: reads the newest snapshot (or
  the one given), the bus GTFS and the street cache; writes
  `data/processed/detours-<stamp>.json` and prints how many detours it
  matched to a route and placed on the map. A few seconds.
- **`septa-detours export site [detours.json]`**: reads the newest
  `detours-<stamp>.json` (or the one given), both GTFS feeds, and the
  saved releases in `data/raw/gtfs/`; writes the data contract to
  `web/data/` (`status.json`, `routes.json`, `network.geojson`,
  `starts.geojson`, `skipped.geojson`, `paths.geojson`, `stops.geojson`,
  `routes/<feed>-<route_id>.json` per route, and
  `timetable/<key>/<YYYY-MM-DD>.json` per bus-feed route and service
  date, yesterday to tomorrow in New York; the types are in
  `src/septa_detours/export/contract.py`). Files are replaced in place;
  route files of routes gone from GTFS, timetables of other dates, and
  other `*.json` and `*.geojson` files directly in `web/data/` (an older
  contract's), are deleted. A release whose timetables can't be read
  prints a `::warning::` line and leaves its dates without any. About 5 s
  plus about 1 s per timetable date, and from about 750 MB of RAM (more
  with more cores, since it prepares route shapes in threads and scans
  `stop_times.txt` with Polars' streaming engine).
- **`python -m http.server -d web`**: serves the map at
  http://localhost:8000, reading what `export site` wrote.

For hosting:

- **`septa-detours export deploy <out>`**: copies `web/` (without
  `test/`, and with `export site`'s data) to `<out>`, which must be new
  or empty, with the code in content-hashed folders (`js-<hash>/`,
  `css-<hash>/`).
- **`septa-detours ingest store <snapshot>`**: adds the snapshot to the
  `snapshots` branch on `origin` if its bytes changed, and pushes. For
  the hosted job; see [`operating.md`](operating.md).

Every command exits 0 when it's done, 1 on an explainable failure (an
`error: ...` line on stderr), and 2 on bad arguments. Each file is
replaced atomically, so a failure never leaves a half-written one.

## Tests and checks

```sh
uv run pytest
node --test web/test/*.test.js cloudflare/trigger/*.test.js
uv run ruff check . && uv run ruff format --check .
uv run ty check
```

`ty` is pinned in the dev group, as its diagnostics change between
releases. `src/` has none; the tests still have some, so CI runs it
without failing the build. In VS Code, the ty extension finds the
dependencies through the selected interpreter: choose `.venv/bin/python`.

The tests use saved real alerts and small excerpts of the real streets
and route shapes (`tests/fixtures/`; how to add one is in each folder's
README), and never touch the network. They mirror `src/septa_detours/`: `tests/<package>/test_<module>.py`
(or `test_<module>_<part>.py` where a module's tests are split), and the
shared modules' tests at the top of `tests/`. `node --test` covers the
page's pure modules only; the drawn map is checked by eye.
