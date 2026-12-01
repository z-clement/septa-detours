# SEPTA Detours

A live map of SEPTA's bus, trolley and rail detours
(https://z-clement.github.io/septa-detours/): it fetches SEPTA's detour
notices, parses their text, matches them to GTFS routes and OpenStreetMap
streets, and publishes the result as a static site. `README.md` covers
what it does and how to run it.

**A cleanup is in progress**: `docs/cleanup-plan.md` holds its items,
decisions and order. Until it's done, "Commands" and "Repo layout" stay at
the end of this file; they move to the README (items D1, D8).

## Working rules

- **Small, reviewable steps.** Before writing, say briefly what you're
  about to change and why, including any design decision it settles; if a
  decision is the user's to make, ask first. After each commit: show what
  changed, explain the reasoning and edge cases, then stop for review.
- **Commits**: Claude may commit each tested step; never push. Check
  `git log` first (the user sometimes commits first). One focused change
  per commit, subject `area: summary` with a lowercase area (a package
  name, or `docs`, `web`, `ci`, `deps`).
- **Before every commit**:
  `uv run ruff check . && uv run ruff format --check .`,
  `uv run pytest`, and
  `node --test web/test/*.test.js cloudflare/trigger/*.test.js`.
- **Stay in scope.** Say so before changing anything outside the item at
  hand. Ask before adding a dependency.
- **Review the user's code** when they share it: bugs, edge cases and
  design problems, and why.
- **Never guess.** Unparseable or ambiguous input becomes `None` plus an
  issue, so the notice reads `partial` or `unknown`. A wrong map is worse
  than an incomplete one.
- **Real fixtures drive tests** (`tests/fixtures/`). Never edit a fixture
  to make a test pass.

## Writing code and docs

- **No history in code**: no dates, "decided", "my call", plan step IDs
  (`U5b`, `M7`) or "tier A/B/C". State a reason that isn't obvious in the
  present tense. The geometry tiers are the *start point* (A), the
  *rejoin and skipped stretch* (B) and the *detour path* (C).
- **Docstrings**: a one-line summary, then only what a caller needs:
  arguments that aren't self-explanatory, the return shape, raised errors,
  and edge cases that change behaviour. No tutorials, real-data counts or
  open questions (those go in `docs/backlog.md`). Keep a short reason when
  a choice looks wrong without it.
- **Comments** say why, not what. Remove duplication instead of
  commenting on it.
- **Code**: type hints on all public functions; small, pure functions
  where possible (especially in `parse/` and `match/`), so they're easy
  to test against fixtures; clear names over comments.
- **Docs**: a neutral voice, present tense. One home for each fact:
  commands in the README, the data contract in `export/contract.py`,
  open work in `docs/backlog.md`, history in `git log`.

## Architecture

Three stages. Each talks to the next only through the shared models in
`src/septa_detours/model.py`; never reach into another stage's internals.

1. **Ingest** (`ingest/`): fetch raw data and store it untouched, in
   `data/raw/` and (for alert snapshots, hosted only) on the `snapshots`
   branch. No parsing or interpretation.
2. **Parse + match**: `parse/` turns an alerts snapshot into
   `DetourNotice`s, with no GTFS knowledge; `match/` ties each to GTFS
   routes and shapes and to OSM streets, giving a `Detour`.
   `match/__main__` runs both.
3. **Export** (`export/`): writes the data contract the page reads
   (`export/contract.py`; JSON and GeoJSON in `web/data/`) and the copy
   of `web/` that is published. The page (`web/`) is plain JS (ES
   modules) with MapLibre GL JS, and no build step.

`cli.py` is the `septa-detours` command: `septa-detours <package> [args]`
runs that package's `__main__` (the same as `python -m
septa_detours.<package>`).

Flag any change to `model.py`: every stage depends on it. A change to the
data contract bumps `SCHEMA_VERSION` in both `export/contract.py` and
`web/js/data.js`.

Shared modules, not stages: `gtfs/` (GTFS tables), `streets/` (OSM
streets and their Parquet cache), `paths.py` (where every file lives,
relative to the repo root, and how it's named), `io.py` (atomic writes)
and `geo.py`
(equirectangular distances). Any stage may import them; they never import
a stage, and they return plain data (Polars frames, `[lon, lat]` lists).

Geometry: equirectangular metres (`geo.py`) for distances; shapely in
`match/skipped.py` (with pyproj, EPSG:2272, US survey feet) and
`export/simplify.py`; networkx in `match/walk.py` and `match/path.py`
(shortest paths along one street's OSM ways).

## Stack

- Python 3.13 (`.python-version`), managed with uv.
- pydantic v2 for the models. It validates structure only: interpreting
  messy text belongs in pure functions in `parse/`, never in validators.
- polars for GTFS tables; pyosmium (`osmium`) reads OSM extracts.
- httpx, in `ingest/` only. Tests use `httpx.MockTransport`; no test
  touches the network.
- pytest; ruff (lint and format); ty (`uvx ty check`; don't add
  diagnostics).
- The page: MapLibre GL JS 5 from unpkg (with SRI hashes), an OpenFreeMap
  basemap, `node --test` for the pure modules. No npm, no JS linter.

## Data notes

- Static GTFS joins: `routes` -> `trips` -> `shapes` (via `shape_id`),
  and `stop_times` -> `stops`.
- Two feeds, stored flat: `data/gtfs/bus/*.txt` and `data/gtfs/rail/*.txt`.
  IDs are only unique within a feed, so every loaded frame carries a
  `feed` column; group and join on `(feed, id)`. The feeds have different
  column sets; only shared columns are loaded.
- Read GTFS as strings (`infer_schema=False`), then cast known-numeric
  columns. Traps: bus `route_id` mixes `124` and `L1`; rail `shape_id`s
  have leading zeros (`001005`) and appear as `538_406` deep in the file.
- The "bus" feed also holds trolleys (route_type 0), metro (1: L1, B1)
  and trackless trolleys (11). Filter modes by `route_type`, not `feed`.
- Integer widths come from the GTFS spec's legal range, not today's data
  (`shape_pt_sequence` is Int32). Lat/lon are Float64.
- GeoJSON coordinates are `[lon, lat]`; GTFS columns are lat, lon.
- Direction names come from SEPTA's `directions.txt` (a non-standard GTFS
  extension, both feeds): `(route_id, direction_id)` -> `"Northbound"`
  etc. `direction_id` 0 means a different compass direction per route
  (route 2: SB, 24: NB, 64: WB). A few bus routes say Inbound, Outbound or
  Loop; rail only Inbound and Outbound. The rail copy has CRLF line
  endings.
- The alerts API still uses pre-2025 route names in places (MFO/BSO,
  trolleys 10/11/13/15/34/36/101/102, MFL/BSL/NHSL; Bus Revolution H, L,
  R); GTFS uses the new ones. See `match/routes.py`.
- Detour text is messy and inconsistent. Real examples go in
  `tests/fixtures/` and drive parser design.
- OSM spells names out, with Philadelphia's direction prefixes: alerts
  say `17th & Washington`, OSM has `South 17th Street` and `Washington
  Avenue`; `JFK Blvd` is `John F. Kennedy Boulevard`. The same name
  repeats across towns (`North Broad Street` exists in NJ and DE too), so
  a name pair alone isn't a location: check it against the route. OSM's
  `tiger:name_base` tag isn't read or needed: `osm_street_keys` drops the
  prefix itself.
- Never commit raw downloads or full GTFS files.

## Testing habits

- Compare whole outputs. Use realistic Philadelphia coordinates (lon
  ~ -75, lat ~ 40) and unequal counts, so swaps show; a "tie" in a float
  test must be binary-exact.
- Mutation-check new logic: break the code, see a test fail. The runner
  is a scratch script (not committed): copy the target, apply
  `(old, new)` pairs that each match exactly once, run pytest with
  `PYTHONDONTWRITEBYTECODE=1` and a fresh `PYTHONPYCACHEPREFIX` per
  mutant (a stale `.pyc` silently tests the wrong code), and restore in
  `finally`. Check a survivor before calling it equivalent.
- A pure refactor passes the existing tests unchanged, and the real
  pipeline output stays byte-identical (`tools/golden.sh`, see
  `docs/cleanup-plan.md`, "Checking a refactor").
- Pins break on purpose: adding a fixture changes parse's `NOT_COMPLETE`
  and `STOP_CLOSURES`, match's `FIXTURE_EXPECTED`, `NO_SHAPES`, `PLACED`,
  `NOT_NEAR_ROUTE` and `START_OUTCOMES`, and the fixture sweeps. Review
  the new items, then update the pins.
- Ruff: SIM300 wants a module constant on the right of `==`; RUF001
  flags literal en dashes and NBSPs, so write `"\u2013"` and `"\u00a0"`
  (`sed -i 's/\xc2\xa0/\\u00a0/g' <file>` fixes typed NBSPs).
- JS tests of time logic set `process.env.TZ = "Asia/Tokyo"`, so a
  missing `timeZone` fails even on a machine in New York time. The drawn
  map can't be tested with `node --test`: check it by eye, or headless
  with the local scripts in `tools/`.

## More docs

- `README.md`: what the site does, running it locally, credits.
- `docs/operating.md`: running the hosted site (the publish job, the
  trigger Worker, refreshing reference data).
- `docs/backlog.md`: open work.
- `docs/notes/`: per-area history and real-data findings. Read the one
  for the area you're about to touch. (The cleanup condenses these into
  `docs/architecture.md`, item D3.)
- `tests/fixtures/alerts/README.md`: what each saved alert shows.

## Until the cleanup moves them: repo layout and commands

```
data/raw/        untouched downloads (gitignored); alerts/ holds API snapshots,
                 osm/ holds Geofabrik extracts (<region>-<YYMMDD>.osm.pbf),
                 gtfs/ holds SEPTA's releases (gtfs_public-<tag>.zip)
data/gtfs/       SEPTA static GTFS (gitignored)
data/processed/  pipeline output (gitignored): detours-<snapshot
                 stamp>.json = match output (one per snapshot);
                 streets.parquet = the street cache
src/septa_detours/{ingest,parse,match,export}/
src/septa_detours/gtfs/   shared GTFS reference data (not a stage): load.py
                          reads tables, shapes.py builds coordinate lists,
                          routes.py finds a route's shapes, unpack.py
                          builds data/gtfs/ from a release, expiry.py
                          warns before a feed ends
src/septa_detours/streets/  shared OSM street reference data (not a stage):
                          load.py reads extracts, cache.py builds/reads the
                          Parquet cache
src/septa_detours/paths.py  shared (not a stage): every default path,
                          relative to the repo root; GEOFABRIK_REGIONS;
                          file names (snapshot, detours, extract, GTFS
                          release) and newest()
src/septa_detours/cli.py  the septa-detours command
src/septa_detours/io.py   shared helper (not a stage): write_bytes_atomic,
                          write_chunks_atomic
src/septa_detours/geo.py  shared helper (not a stage): EARTH_RADIUS_M,
                          metres_between, distance_to_line_m
                          (equirectangular metres)
src/septa_detours/model.py
web/             map frontend: index.html, favicon.svg,
                 manifest.webmanifest + icons/ (add to home screen; PNGs
                 rendered from icons/icon.svg), css/app.css (design
                 tokens in :root), js/ (ES modules: main, data, mapview =
                 the only maplibregl user, sidebar = the sidebar DOM;
                 format, routes, detours, state, sheet, near = pure;
                 dom = shared DOM helpers), test/ (node --test);
                 web/data/ holds the data contract (`export site`;
                 gitignored)
tests/fixtures/  saved real alerts, including ugly/ambiguous ones;
                 alerts/ holds API route entries + an annotated README
docs/            operating.md (running the hosted site), backlog.md,
                 cleanup-plan.md, plans (all done: web-plan.md,
                 geography-plan.md, ui-plan.md, hosting-plan.md,
                 mobile-plan.md) and notes/ (per-area history)
.github/         workflows/publish.yml (the hosted job), test.yml (CI),
                 dependabot.yml
cloudflare/      trigger/worker.js: the Cloudflare Worker that starts
                 publish every 15 min (pasted into the dashboard;
                 node --test tests beside it)
tools/           local helper scripts (gitignored): shot.mjs, headless
                 screenshots; steps.mjs, scripted headless checks (CDP:
                 touch, insets, location; renders the icons); shots.sh,
                 a before/after screenshot set; golden.sh, the pipeline's
                 output for diffing a refactor
```

- Run tests: `uv run pytest`; JS (pure modules only, no npm):
  `node --test web/test/*.test.js cloudflare/trigger/*.test.js`
- Lint/format: `uv run ruff check . && uv run ruff format .`
- Run everything from the repo root (default paths are relative to it).
  The map pipeline: `ingest` -> `match` -> `export site` -> serve.
- Fetch an alerts snapshot (from the repo root):
  `uv run python -m septa_detours.ingest` ->
  `data/raw/alerts/<UTC stamp>.json`
- Check the GTFS end dates (warns within 14 days; always exits 0):
  `uv run python -m septa_detours.gtfs check`
- Unpack a saved GTFS release into `data/gtfs/{bus,rail}/` (default: the
  newest in `data/raw/gtfs/`; replaces the old tables):
  `uv run python -m septa_detours.gtfs unpack [release_zip]`
- Store a snapshot on the `snapshots` branch (hosted job only; pushes):
  `uv run python -m septa_detours.ingest store <snapshot>`
- Fetch SEPTA's GTFS release in effect (skips it if already saved):
  `uv run python -m septa_detours.ingest gtfs` ->
  `data/raw/gtfs/gtfs_public-<tag>.zip`
- Fetch OSM extracts (occasionally, ~540 MB):
  `uv run python -m septa_detours.ingest osm` ->
  `data/raw/osm/{pennsylvania,new-jersey,delaware}-<YYMMDD>.osm.pbf`
- Build the street cache after fetching extracts (~30 s, ~1.2 GB RAM):
  `uv run python -m septa_detours.streets` ->
  `data/processed/streets.parquet`
- Parse + match a snapshot (~2 s; needs the bus GTFS and the street cache):
  `uv run python -m septa_detours.match [snapshot]` (default: newest in
  `data/raw/alerts/`) -> `data/processed/detours-<stamp>.json`; prints
  `(N detours: M matched to a route, K placed)`
- Export the data contract (~9 s, ~350 MB RAM; needs both GTFS feeds):
  `uv run python -m septa_detours.export site [detours.json]` (default:
  newest `detours-<stamp>.json`) -> `web/data/{status,routes}.json`,
  `{network,starts,skipped,paths}.geojson`, `routes/<feed>-<route_id>.json` (one per
  route, 181); overwrites in place, deletes route files of routes gone
  from GTFS. Types: `export/contract.py`
- Export one route's shapes (debugging tool, not used by the page):
  `uv run python -m septa_detours.export route bus 21` ->
  `web/data/bus-21.geojson`
- Build the copy to publish (hosting): `uv run python -m
  septa_detours.export deploy <out>` -> `<out>/` = `web/` without
  `test/`, code in `js-<hash>/`, `css-<hash>/` (refuses a non-empty
  `<out>`). Locally, serve `web/` as is
- Hosted: `.github/workflows/publish.yml` runs ingest gtfs -> gtfs unpack
  -> gtfs check -> ingest -> match -> export site -> export deploy
  -> Pages -> ingest store, every 15 minutes (started by the Cloudflare
  Worker; GitHub's schedule is the backup). `test.yml` runs lint and
  both test suites on pushes and pull requests. Running it all:
  `docs/operating.md`
- Serve the map: `python -m http.server -d web`, then open
  http://localhost:8000 (it reads the files `export site` writes)
