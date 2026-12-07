# SEPTA Detours

A live map of SEPTA's bus, trolley and rail detours
(https://phldetours.fyi/): it fetches SEPTA's detour
notices, parses their text, matches them to GTFS routes and OpenStreetMap
streets, and publishes the result as a static site. `README.md` covers
what it does and how to run it.

## Working rules

- **Small, reviewable steps.** Before writing, say briefly what you're
  about to change and why, including any design decision it settles; if a
  decision is the user's to make, ask first. After each commit: show what
  changed, explain the reasoning and edge cases, then stop for review.
  When told to continue, make several tested commits, then give one
  summary of them; still stop for any decision that is the user's.
- **Commits**: Claude may commit each tested step; never push. Check
  `git log` first (the user sometimes commits first). One focused change
  per commit, subject `area: summary` with a lowercase area (a package
  name, or `docs`, `web`, `tests`, `ci`, `deps`, `repo`).
- **Before every commit**:
  `uv run ruff check . && uv run ruff format --check .`,
  `uv run pytest`, and
  `node --test web/test/*.test.js cloudflare/trigger/*.test.js`; and
  `uv run ty check` reports no more diagnostics than before.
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
  commands in `docs/development.md`, the data contract in
  `export/contract.py`,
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
relative to the repo root, and how it's named), `io.py` (atomic writes),
`clock.py` (SEPTA's time zone and today's date in it), `feeds.py` (the
`Feed` names, without polars, so `model.py` can import them) and
`geo.py` (the `LonLat`/`Line` types, `LocalProjection`, distances).
Any stage may import them; they never import a stage, and they return
plain data (Polars frames, `[lon, lat]` lists).

Geometry: equirectangular metres from `geo.LocalProjection` for distances
and `export/simplify.py`'s flat geometry (the page's `web/js/geo.js`
measures the same way); shapely in `match/skipped.py` (with pyproj,
EPSG:2272, US survey feet) and `export/simplify.py`; networkx in
`match/walk.py` and `match/path.py` (shortest paths along one street's
OSM ways).

## Stack

- Python 3.13 (`.python-version`), managed with uv.
- pydantic v2 for the models. It validates structure only: interpreting
  messy text belongs in pure functions in `parse/`, never in validators.
- polars for GTFS tables; pyosmium (`osmium`) reads OSM extracts.
- httpx, in `ingest/` only. Tests use `httpx.MockTransport`; no test
  touches the network.
- pytest; ruff (lint and format); ty (`uv run ty check`, pinned in the
  dev group, non-blocking in CI; `src/` has no diagnostics: keep it so,
  and don't add any in tests).
- The page: MapLibre GL JS 5 (vendored in `web/vendor/`), an OpenFreeMap
  basemap, `node --test` for the pure modules. No npm, no JS linter.

## Data notes

- Static GTFS joins: `routes` -> `trips` -> `shapes` (via `shape_id`),
  and `stop_times` -> `stops`.
- Two feeds, stored flat: `data/gtfs/bus/*.txt` and `data/gtfs/rail/*.txt`.
  IDs are only unique within a feed, so every loaded frame carries a
  `feed` column; group and join on `(feed, id)`. The feeds have different
  column sets; only shared columns are loaded.
- Read GTFS as strings (`infer_schema=False`), then cast known-numeric
  columns: each loader's `*_SCHEMA` in `gtfs/load.py`, which tests import
  to build frames (never copy it). Traps: bus `route_id` mixes `124` and `L1`; rail `shape_id`s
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

- Tests mirror `src/`: `tests/<package>/test_<module>.py` (pytest's
  importlib mode, so names repeat across folders); the shared modules'
  tests sit at the top of `tests/`. The page's tests are
  `web/test/<module>.test.js`.
- Compare whole outputs. Use realistic Philadelphia coordinates (lon
  ~ -75, lat ~ 40) and unequal counts, so swaps show; a "tie" in a float
  test must be binary-exact.
- Mutation-check new logic: break the code, see a test fail. The runner
  is a scratch script (not committed): copy the target, apply
  `(old, new)` pairs that each match exactly once, run pytest with
  `PYTHONDONTWRITEBYTECODE=1` and a fresh `PYTHONPYCACHEPREFIX` per
  mutant (a stale `.pyc` silently tests the wrong code), and restore in
  `finally`. Check a survivor before calling it equivalent. JS the same
  way, with `node --test web/test/*.test.js`.
- A pure refactor passes the existing tests unchanged, and the real
  pipeline output stays byte-identical: run `tools/golden.sh` before and
  after (about 2 min, with the real data in `data/`; usage in its
  header) and `diff -r` the two. If the output changes, show what changed
  and ask before keeping it.
- Pins break on purpose: adding a fixture changes parse's `NOT_COMPLETE`
  and `STOP_CLOSURES`, match's `FIXTURE_EXPECTED`, `NO_SHAPES`, `PLACED`,
  `NOT_NEAR_ROUTE` and `START_OUTCOMES`, and the fixture sweeps. Review
  the new items, then update the pins. A route new to the fixtures also
  needs its real IDs in match's `DIRECTION_NAMES`, `SHAPES` and
  `BUS_ROUTE_IDS`.
- Ruff: SIM300 wants a module constant on the right of `==`; RUF001
  flags literal en dashes and NBSPs, so write `"\u2013"` and `"\u00a0"`
  (`sed -i 's/\xc2\xa0/\\u00a0/g' <file>` fixes typed NBSPs).
- JS tests of time logic set `process.env.TZ = "Asia/Tokyo"`, so a
  missing `timeZone` fails even on a machine in New York time. The drawn
  map can't be tested with `node --test`: check it by eye, or headless
  with the local scripts in `tools/`.
- `tools/` is gitignored (on the author's machine, not in a clone):
  `shot.mjs` and `steps.mjs` (headless Brave over CDP: screenshots,
  touch, insets, location; usage in each header), `shots.sh` (a
  before/after screenshot set), `golden.sh` (the pipeline's output,
  for diffing a refactor). To refactor the page's DOM code, record a
  `steps.mjs` run (taps, drags, hash links, Back, banners, reading state
  with `eval`) before the change, check it repeats exactly, and diff it
  after each step. Run them with Node 20's `--experimental-websocket`.

## More docs

- `README.md`: what the site does, running it locally, credits.
- `docs/development.md`: every command, with what it reads and writes,
  and the checks to run.
- `docs/operating.md`: running the hosted site (the publish job, the
  trigger Worker, refreshing reference data).
- `docs/backlog.md`: open work.
- `docs/architecture.md`: how the pipeline and the page work, and why.
  Read the part you're about to touch.
- `tests/fixtures/alerts/README.md`: what each saved alert shows.
