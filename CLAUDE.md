# SEPTA Detours

A tool that maps SEPTA service detours: it collects detour notices, turns them
into structured data, matches them to the transit network, and shows them on a map.

## How I want to work (read this first)

This is a learning project. Claude may write the implementation, but
slowly and methodically, so I can follow and review every step.

- Work in small increments: one function (or one small group of tests) at
  a time. Don't write a whole module in one go.
- Before writing, say briefly what you're about to write and why, including
  any design decision it settles. If a decision is genuinely mine to make,
  ask first.
- After each increment: run the tests and lint, show me what changed,
  explain the reasoning and edge cases, then **stop for me to check before
  moving on**.
- Write tests alongside the code, driven by real fixtures, and
  mutation-check them (break the code, see the test fail).
- When I show you code I wrote, review it: point out bugs, edge cases, and
  design problems, and explain *why*.
- Don't make changes outside the file or function we're working on. If you
  think something elsewhere should change, tell me instead.
- Ask before adding a new dependency.

## Architecture

Three stages. Each stage only talks to the next through the shared models
in `model.py`: parse -> match through `DetourNotice`, stage 2 -> export
through `Detour`. Never let one stage reach into another's internals.

1. **Ingest** (`src/septa_detours/ingest/`): fetch only. Save raw responses
   untouched to `data/raw/`. No parsing or interpretation here.
2. **Parse + match** (`parse/`, `match/`): turn raw text/alerts into structured
   fields (parse), then tie those to GTFS routes, stops, and shapes (match).
3. **Export + present** (`export/`, `web/`): write GeoJSON for the frontend and
   render it on a map.

The shared data types live in `src/septa_detours/model.py`. If any model
there changes, flag it, since every stage depends on them.

## Repo layout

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
                          Parquet cache; never imports from a stage
src/septa_detours/io.py   shared helper (not a stage): write_bytes_atomic,
                          write_chunks_atomic
src/septa_detours/geo.py  shared helper (not a stage): EARTH_RADIUS_M,
                          metres_between, distance_to_line_m
                          (equirectangular metres)
src/septa_detours/model.py
web/             map frontend (the detours map): index.html, favicon.svg,
                 manifest.webmanifest + icons/ (add to home screen; PNGs
                 rendered from icons/icon.svg), css/app.css (design
                 tokens in :root),
                 js/ (ES modules: main, data, mapview = the only
                 maplibregl user, sidebar = the sidebar DOM; format,
                 routes, detours, state, sheet, near = pure),
                 dom = shared DOM helpers, test/
                 (node --test); web/data/ holds the data contract
                 (`export site`; gitignored)
tests/fixtures/  saved real alerts, including ugly/ambiguous ones;
                 alerts/ holds API route entries + an annotated README
docs/            operating.md (running the hosted site), backlog.md,
                 plans (all done: web-plan.md, geography-plan.md,
                 ui-plan.md, hosting-plan.md, mobile-plan.md) and
                 notes/ (detailed
                 per-area history)
.github/         workflows/publish.yml (the hosted job), test.yml (CI),
                 dependabot.yml
cloudflare/      trigger/worker.js: the Cloudflare Worker that starts
                 publish every 15 min (pasted into the dashboard;
                 node --test tests beside it)
tools/           local helper scripts (gitignored): shot.mjs, headless
                 screenshots; steps.mjs, scripted headless checks (CDP:
                 touch, insets, location; renders the icons); shots.sh,
                 a before/after screenshot set
```

## Stack

- Backend: Python 3.13 (pinned in `.python-version`), managed with uv
- Frontend: MapLibre GL JS 5 (from unpkg, with SRI hashes), plain JS ES
  modules, no build step. Keyless basemap: OpenFreeMap. May move to
  TypeScript + Vite later (triggers in `docs/web-plan.md`)
- Tests: pytest
- Formatting/linting: ruff (Python). No JS linter for now
- Type checking: ty (Astral), via the VS Code extension; editor interpreter
  must be `.venv/bin/python`. From the shell: `uvx ty check`
- GTFS tables: polars (added). Shapely/geometry stays out of polars; build
  it from plain coordinate lists in `match/`
- Models: pydantic v2 (added). Validates structure only; messy-text
  interpretation lives in pure functions in `parse/`, never in validators
- HTTP: httpx (added, ingest only). Tests use `httpx.MockTransport`; no
  test touches the network
- OSM: pyosmium (`osmium`, added; reads `.osm.pbf` and `.osm` XML). It
  pulls in `requests`/`urllib3` (unused by us)
- Geometry: shapely + pyproj (added for tier B, `match/skipped.py`;
  project to EPSG:2272, US survey feet). Tier A's geometry stays
  hand-written (`match/crossings.py`, equirectangular metres).
- Graphs: networkx (added for tier C, `match/walk.py`): one street's
  ways per leg, shortest paths along it.

## Commands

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

## Data notes

- Static GTFS joins: `routes` -> `trips` -> `shapes` (via `shape_id`) and
  `stop_times` -> `stops`. Remind me of this if I get tangled.
- Two feeds, stored flat: `data/gtfs/bus/*.txt` and `data/gtfs/rail/*.txt`.
  IDs are only unique within a feed, so every loaded frame carries a `feed`
  column; group/join on `(feed, id)`.
- Always read GTFS as strings (`infer_schema=False`), then cast known-numeric
  columns. Real traps: bus `route_id` mixes `124`/`L1`; rail `shape_id`s
  have leading zeros (`001005`) and appear as `538_406` deep in the file.
- The two feeds have different column sets; only shared columns are loaded.
- The "bus" feed also holds trolleys (route_type 0), metro (1, L1/B1), and
  trackless trolleys (11). Filter modes by `route_type`, not `feed`.
- Choose integer widths from the GTFS spec's legal range, not today's data
  (e.g. `shape_pt_sequence` is Int32). Lat/lon are Float64.
- GeoJSON coordinates are `[lon, lat]`; GTFS columns are lat, lon.
- Direction names come from SEPTA's `directions.txt` (a non-standard GTFS
  extension, both feeds): `(route_id, direction_id)` -> `"Northbound"` etc.
  `direction_id` 0 means a different compass direction per route (route
  2: SB, 24: NB, 64: WB). A few bus routes say Inbound/Outbound/Loop; rail
  only Inbound/Outbound. The rail copy has CRLF line endings.
- The alerts API still uses pre-2025 route names in places (MFO/BSO,
  trolleys 10/11/13/15/34/36/101/102, MFL/BSL/NHSL; Bus Revolution H, L,
  R); GTFS uses the new ones. See `match/routes.py`.
- Detour text is messy and inconsistent. Real examples go in `tests/fixtures/`
  and should drive parser design. Never "fix" a fixture to make a test pass.
- Treat unparseable or ambiguous detours as `unknown` rather than guessing.
  A wrong map is worse than an incomplete one.
- Never commit raw downloads or full GTFS files.
- OSM names are spelled out with Philly's direction prefixes: alerts say
  `17th & Washington`, OSM has `South 17th Street` / `Washington Avenue`;
  `JFK Blvd` is `John F. Kennedy Boulevard`. The same name repeats across
  towns (`North Broad Street` exists in NJ/DE too), so a name pair alone
  isn't a location: check it against the route. OSM's `tiger:name_base`
  tag (bare name, e.g. `Broad`) isn't read and isn't needed:
  `osm_street_keys` drops the prefix itself.

## Conventions

- Type hints on all public functions.
- Small, pure functions where possible, especially in `parse/` and `match/`,
  so they're easy to test against fixtures.
- Prefer clear names over comments; use docstrings for intent and edge cases.
- Commit small and often. I review diffs, so keep changes focused.

## Current state

Live at https://z-clement.github.io/septa-detours/ since 2026-11-27
(history in `docs/notes/`, plans in `docs/`):

- **The pipeline**: `ingest` -> `match` (parse + match: route, shapes,
  start point, rejoin, skipped stretch, the detour's own path walked
  along OSM streets, daily hours) -> `export site` (the data contract,
  `export/contract.py`, **schema 11**) -> `web/`.
- **The page** (web plan W1-W6, UI plan U1-U8): sidebar / bottom sheet
  with search, mode chips, route list and a route panel of detour cards;
  focus via URL hash; only detours in effect, by the page's clock and
  their daily hours; a legend; keyboard and screen-reader pass; a
  stale-data banner and a reload offer when newer detours are out.
- **Mobile** (`docs/mobile-plan.md`, M1-M9): a draggable sheet, Back
  that never reopens a closed route, notches and landscape, locate me
  (also asked on load) and "Near you" (routes within a mile), Share,
  add to home screen,
  stop closures told apart from detours (`DetourNotice.kind`, parse to
  page), and a UI pass (design tokens, chips, buttons, 44 px rows).
- **Geography** (geography plan tiers A-C): start points, rejoins,
  skipped stretches (cut from the drawn line), detour paths with turn
  checks, and a lead-in from the route when the start sits off it.
- **Hosting** (`docs/hosting-plan.md`): GitHub Actions every 15 min ->
  GitHub Pages; snapshots on the `snapshots` branch; CI and Dependabot.
  Then a whole-project check and cleanup, a README and an MIT LICENSE.
- Tests: ~1880 Python, ~225 JS. The map can be rendered headless
  (Brave + CDP, `tools/shot.mjs`, see `docs/notes/export-and-web.md`).

## Next

**Cleanup first**: read `docs/cleanup-plan.md` (the 2026-11-30 audit:
findings, decisions to ask, how to work now that the repo is public).

Detours that end at a terminus or layover (no `Reg Rt`, never rejoin;
route 47 SB "Into, Whitman Plaza"): next up, `docs/backlog.md`. Paths
without `Reg Rt` that end back on the route are done (2026-11-30,
`DetourNotice.rejoin_stated`). Also in the backlog: route 103's starts
aren't placed (its steps parse now). Deploy the trigger Worker (`docs/operating.md`, "Setting up the
trigger"; my Cloudflare account) and check it keeps the site fresh;
then, with more snapshots stored, the parse-failure report
(`docs/backlog.md`). Testers'
feedback on the mobile pass (live since 2026-11-28). Left for later:
the two unchecked turns and cutting the skipped stretch from an
off-route start's lead-in (`docs/geography-plan.md`, tier C
follow-ups), two-street detours,
`source_key` twins, message-vs-API questions, routes H/L/R/XH (left
unmatched, decided) and using the stored snapshots (`docs/backlog.md`).
Closed stops are now marked where SEPTA names them (M8); placing each
skipped stop along a detour (tier A step 4) may still not be needed:
closures are well signed in person; detours aren't.

## Testing habits (cross-cutting)

Details and their origins are in `docs/notes/`; the short version:

- Mutation-check every increment: break the code, see a test fail. The
  runner is a scratch script (not committed): copy the target, apply
  `[(old, new), ...]` pairs that must each match exactly once, run pytest
  with `PYTHONDONTWRITEBYTECODE=1` and a fresh `PYTHONPYCACHEPREFIX`
  temp dir per mutant (a stale `.pyc` silently tests the
  wrong code), restore in `finally`. Before calling a survivor
  "equivalent", check it (e.g. `strict=False` is *not* equivalent for
  `read_detours`).
- Compare whole outputs; use realistic Philly coordinates (lon ~ -75, lat
  ~ 40) so lat/lon swaps show; make counts unequal so swaps show; a "tie"
  in float tests must be binary-exact.
- Pins break on purpose: adding a fixture breaks parse's `NOT_COMPLETE`,
  `STOP_CLOSURES`, match's `FIXTURE_EXPECTED`, `NO_SHAPES`, `PLACED`, `NOT_NEAR_ROUTE`,
  `START_OUTCOMES` and the sweep counts. Review the new items, then
  update the pins.
- Ruff gotchas: SIM300 wants a module constant on the *right* of `==`;
  RUF001 flags literal en dashes / NBSPs (write `"\u2013"`, `"\u00a0"`;
  Claude has typed literal NBSPs before: `sed -i
  's/\xc2\xa0/\\u00a0/g' <file>`).
- ty: 52 pre-existing diagnostics (`uvx ty check`, ty 0.0.112,
  2026-11-30; one more per new `DetourNotice` field from `test_model.py`'s
  untyped `make_notice` helper), mostly `**dict` test helpers and `dict`
  invariance vs `Properties`; don't add more.
- JS: `node --test web/test/*.test.js` for pure modules (no DOM, no
  `maplibregl`). Tests set `process.env.TZ = "Asia/Tokyo"`: this machine
  is on New York time, so a missing `timeZone` would otherwise pass. The
  drawn map can't be checked headless; check it by eye.

## Detailed notes

`docs/notes/README.md` indexes one file per area (gtfs, ingest, streets,
model, fixtures, parse, match, export and web): what was built, why
(mostly my decisions), real-data numbers and test findings. Read the one
for the area you're about to touch before changing it, and add to it
(not to this file) when an increment lands. Keep this file short:
working rules, architecture, commands, data notes, current state.
