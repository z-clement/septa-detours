# Architecture

How the pipeline turns SEPTA's detour notices into a map, and why it is
built the way it is. Commands: [`development.md`](development.md).
Running the hosted site: [`operating.md`](operating.md). Open work:
[`backlog.md`](backlog.md).

## The pipeline

```mermaid
flowchart LR
    api[SEPTA alerts API] -->|ingest| raw["data/raw/alerts/*.json"]
    gh[SEPTA GTFS releases] -->|ingest gtfs, gtfs unpack| gtfs[data/gtfs/]
    osm[Geofabrik OSM extracts] -->|ingest osm, streets| cache[data/processed/streets.parquet]
    raw -->|match| detours["data/processed/detours-*.json"]
    gtfs --> detours
    cache --> detours
    detours -->|export site| data[web/data/]
    gtfs --> data
    data --> page[the page, web/]
    page -->|export deploy| pages[GitHub Pages]
    raw -->|ingest store| branch[snapshots branch]
```

Three stages, each talking to the next only through files and the shared
models in `src/septa_detours/model.py`:

1. **Ingest** fetches raw data and saves it untouched, so a parser bug can
   always be fixed and re-run against the original. The alerts come from
   SEPTA's JSON API (`www3.septa.org/api/Alerts/index.php`): a list of
   about 185 route entries, each with a `detour` list of
   `{location_start, location_end, start, end, message, reason}`. A
   snapshot is saved per fetch, named by its fetch time in UTC.
2. **Parse + match** turns each detour entry into a `DetourNotice`
   (`parse/`, text only, no GTFS), then ties it to GTFS routes and shapes
   and to OSM streets, giving a `Detour` (`match/`). The output of one
   snapshot is one `detours-<stamp>.json` (`model.dump_detours`).
3. **Export** writes the data contract the page reads (`web/data/`, typed
   in `export/contract.py`), and the copy of `web/` that is published.

Shared modules, not stages, hold what several stages need: `gtfs/`
(tables), `streets/` (the OSM street cache), `paths.py` (where files
live and how they're named), `io.py` (atomic writes), `clock.py`
(SEPTA's time zone and today's date in it), `feeds.py` (the GTFS feeds'
names, apart from `gtfs/` so the models don't import polars) and
`geo.py` (lon/lat types, the local projection, distances). They never
import a stage.

## Never guess

A wrong map is worse than an incomplete one. When a value can't be read
or placed without guessing, it becomes `None` plus an issue (a short
reason string), and the detour is still listed, just not drawn:

- Parse: each field parser raises `ValueError` with a reason, and
  `parse_detour` turns it into `None` and a field-prefixed issue
  (`"start: unrecognized datetime ..."`). A notice is `complete`,
  `partial` (anything is missing or doubtful) or `unknown` (no start
  location, or no time at all).
- Match: an unknown route gives `match=None`; two crossings that could be
  the start give no start point; a turn that disagrees with the message
  gives no path.
- The page lists what it can't draw: "Not on the map" for unmatched
  detours, "Location not found on the map" on a card.

## Parse

The detour text is shorthand with typos: `"SB via 17th St, Left on
Spring Garden St, Right on Broad St, ... Reg Rt"`. Parse reads, from each
entry:

- **times** from the API's `start`/`end` (local time, America/New_York;
  a time in the DST gap or overlap is read and flagged, not rejected).
  The API's times win over times in the message.
- **direction**: exactly one of NB/SB/EB/WB in the message, else none.
- **locations**: `location_start` and `location_end` as an intersection
  (`"17th & Washington"`) or a segment (`"Market St btwn 23rd & 19th"`).
  Only an unreadable start is an issue: the end can come from the path.
- **route steps**: the `via` street, then each `Left on`/`Right on`, up
  to `Reg Rt` (back on the regular route); `rejoin_stated` says whether
  the message says so.
- **daily hours** ("7am - 4pm Mon - Fri"), read from the text before
  `via`.
- **kind**: a stop closure (a stop discontinued, no `via`) or a detour.
  Anything unclear is a detour.

`source_key` hashes the normalized `(route_id, location_start, start)` so
the same detour can be followed across snapshots; it isn't an identity
(`docs/backlog.md`: direction twins share one).

## Match

- **Route**: the API's IDs (`bus_route_21`) map to GTFS route IDs; a
  small table covers the 2025 Metro renames (`rr_route_mfo` -> `L1_OWL`,
  trolley 15 -> `G1`). Bus Revolution renames (H, L, R, XH) stay
  unmatched until a trustworthy source of the mapping exists.
- **Shapes**: every shape of the route in the notice's direction.
- **Geometry**, in three layers, each useful alone:
  1. **Start point**: where the `location_start` streets cross, within
     500 m of the route. OSM ways that share nodes are crossings; nodes
     within 100 m of each other are one crossing. When `location_start`
     isn't a crossing at all ("PNC Center"), the start is the turn-off:
     where the message's first two streets cross, within 30 m of the
     affected shapes.
  2. **Rejoin point and skipped stretch**: the crossing of the
     message's last two streets, within 30 m of the affected shapes; the
     stretch of route from where the bus leaves it (the path's first
     point, else the start) to the rejoin is cut from the shape
     (shapely, projected to EPSG:2272), and dropped as doubtful when it
     is over 3 times the distance between its ends plus 100 m.
  3. **Detour path**: each street of the message walked (networkx
     shortest path along that street's OSM ways, plus the ways of other
     names up to 50 m long that join it to itself at a junction) to its
     nearest crossing with the next one, from the start, or from the
     turn-off when the start isn't on the first street turned onto. If
     the path then can't get back to the route, the turn onto the last
     street is tried at each further crossing, and kept when exactly
     one leads back ("Left on 6th, Left on Washington": South
     Washington Square crosses 6th before Washington Avenue). Turns are
     read about 100 m from each corner and must agree with the
     message's left/right (two kinds of turn aren't
     checked yet: see the backlog). A street that leads back onto the
     one before it ("Left on 90th, Left on Tinicum") is a U-turn across
     a divided road: it leaves the corner for another node of the same
     crossing, and of the corner's nodes (one per carriageway), the
     single one whose turns agree is kept. Without a rejoin crossing, the
     last street is walked until it comes back within 30 m of the route,
     but only when the message states the rejoin. A start that sits off
     the route gets a lead-in walked back along the first street.

Street names: alerts write `17th & Washington`, OSM has `South 17th
Street` and `Washington Avenue`. `match/streets.py` normalizes both sides
(dots, case, a few street types, a short alias table built from real
typos) and drops OSM's direction prefixes. A few OSM names also answer
to the name alerts use for that street: 5th and 6th along Independence
Mall are `Independence Mall East`/`West` in OSM, and Columbus Blvd is
`Christopher Columbus Boulevard`. A street type may be left
out, but one the alert gives must match (`JFK Blvd` isn't `JFK
Drive`). Matching is exact after that, never fuzzy; the same name in
another town is ruled out by the distance to the route.

Distances, and the export's flat geometry, use one equirectangular
projection (`geo.LocalProjection`): accurate to well under 1% over a few
kilometres. The page's `web/js/geo.js` measures the same way. Only the
skipped stretch uses a real projection (EPSG:2272).

## Reference data

- **GTFS**: SEPTA's releases on GitHub (`septadev/GTFS`, tagged
  `v<YYYYMMDD><revision>`). A release comes out days before its service
  starts, so the pipeline takes the newest release *in effect* on New
  York's date, not GitHub's "latest". Both feeds (bus and rail) are
  stored flat in `data/gtfs/{bus,rail}/`; IDs are unique only within a
  feed.
- **Streets**: OpenStreetMap, from Geofabrik's state extracts
  (Pennsylvania, New Jersey and Delaware: bus routes reach Trenton and
  Claymont). The public Overpass servers refuse bulk use, so the extracts
  are read locally and reduced to a Parquet cache of named road ways in
  the box around SEPTA's stops plus 2 km. Streets change slowly, so the
  cache is rebuilt once a month.

## Export and the data contract

`export site` writes, under `web/data/`: `status.json` (provenance,
totals, unmatched detours), `routes.json` (the route catalog), the
overview files `network.geojson`, `starts.geojson`, `skipped.geojson` and
`paths.geojson`, every served stop in `stops.geojson`, and one
`routes/<feed>-<route_id>.json` per route, fetched when the page focuses
that route, and the timetables (below). `export/contract.py` types
every file; a change bumps `SCHEMA_VERSION` there and in
`web/js/data.js`, and a page that reads a version it doesn't know asks
for a reload.

- Lines are simplified (Douglas-Peucker) and rounded to 5 decimals
  (about 1 m). The overview draws a covering set: per route and
  direction, the longest shape plus any other that runs somewhere else,
  cut into non-overlapping pieces, so one street isn't drawn twice.
- A placed detour's dot (`starts.geojson`) sits where its path begins,
  where the bus leaves the route, which can be off the alert's named
  start (a lead-in) or away from it (a path from the turn-off); without
  a path, at the start. The route file's `start_point` stays the named
  crossing.
- A route's stops are the rows of SEPTA's `route_stops.txt` that some
  trip calls at (from `stop_times.txt`): the file also keeps stops no
  trip serves any more. Each direction in a route file lists its stops
  in that file's order, which is one list per direction, so an order,
  not a path. `stops.geojson` has each stop once, keyed by feed and
  `stop_id` (IDs are unique only within a feed), with the routes that
  serve it.
- A detour's bypassed stops are its direction's stops beside the skipped
  stretch, measured from the full GTFS shape rather than the simplified
  line the page draws. A stop near either end is left out: at the start
  or rejoin corner, which side of the crossing it's on decides whether
  the bus still serves it, and the ends are OSM nodes a few metres off
  the shape (the distances are `export/site.py`'s `BYPASS_*`).
- Scheduled stop times, for other clients (the page doesn't read them):
  `timetable/<key>/<date>.json` per bus-feed route and service date,
  yesterday, today and tomorrow in New York (`clock.timetable_dates`),
  and `status.json`'s `timetables` names each date's `feed_version`.
  Each date comes from the saved release in effect on it, so around a
  changeover adjacent dates come from different releases: SEPTA
  publishes a release days before it starts, keeps most `trip_id`s and
  changes some stops, so the newest release would put times at the wrong
  stops for the days before its start. A date that release doesn't
  cover (its `feed_info` range and calendar) gets no files and a `null`
  version, never a neighbouring release's. Times are converted to POSIX
  seconds once, here, by GTFS's rule (from noon minus 12 hours on the
  service date), which keeps times past midnight and on clock-change
  days right. A release that can't be read, or whose stop times name
  stops it doesn't list, leaves its dates `null` with a warning, and the
  detours still publish. Each date is read on its own, about 900,000
  stop times on a weekday, to keep memory down.
- Files are overwritten in place, each atomically; a page loading during
  an export may rarely mix two exports, which the next export fixes.
- Whether a detour is in effect is decided by the page, at the time
  you look: export writes start, end and daily hours, not a state.

## The page

Plain JavaScript ES modules with no build step, and MapLibre GL JS 5,
served from `web/vendor/` (version 6 is ESM-only and loads its worker
from a separate file). The basemap is OpenFreeMap's Positron.

- `main.js` wires everything; `data.js` fetches and checks the contract;
  `mapview.js` is the only module that uses MapLibre; `sidebar.js` and
  `dom.js` build the sidebar; `sheetview.js` (the mobile sheet),
  `history.js` (the URL and Back) and `freshness.js` (the data's
  age) wire their parts. `format`, `routes`, `detours`, `state`, `sheet`,
  `near`, `geo`, `saved` and `share` are pure and tested with
  `node --test`.
- One store (`state.js`) holds the focused route, the selected detour,
  search, modes, the rider's location, the saved routes, the sheet and
  the clock; the URL hash mirrors the focus
  (`#route=bus-21&detour=<source_key>`), so links can be shared, and Back
  closes a route the page opened.
- Saved routes (`saved.js`) live in the query string, by short name
  (`?routes=21,47,L1`), so a bookmark opens on just those; the query
  string, not the hash, because it stays put while routes open and
  close. The list's stars and the route panel's Save button rewrite it
  in place, so the address bar is always the link to bookmark. Saves
  aren't history: Back to an older entry keeps them, and Share leaves
  them out. `localStorage` keeps the last set used, in the same form: a
  link with `?routes=` wins (and is kept); a visit without one opens on
  the kept set and writes it into the address bar. Blocked storage
  leaves the link as the only copy.
- Saved routes on load filter the list and the overview map
  (`savedOnly`; an open route is drawn whether saved or not). Routes
  saved during a visit that started with none don't, so the list being
  picked from doesn't shrink. "Show all" lifts the filter for the visit
  without changing the URL.
- The map draws only detours in effect now, by their dates and daily
  hours in Philadelphia time, refreshed every minute. Upcoming and ended
  detours stay in the route's panel. Below zoom 13 each route gets one
  numbered marker per place.
- A focused route draws its stops from zoom 14, from the route file it
  already fetched (not `stops.geojson`, too big to load up front); a
  tap on one shows its name, ID and wheelchair access. A stop is dimmed
  while detours in effect bypass it in every direction that calls there
  (`bypassedStops`); a detour without a direction counts only for stops
  one direction alone lists.
- Below 700 px wide, the sidebar becomes a bottom sheet you can drag.
  The page can be added to the home screen; it has no offline mode.
- Your location (to list routes within a mile) stays in the browser.
- Freshness: `status.json` is fetched fresh and every other data file as
  `?v=<generated_at>`, and `export deploy` puts the code in
  content-hashed folders, so cached files from two exports never mix.
  The page warns when its data is over an hour old, and checks every
  5 minutes for newer data, offering a reload.

## Hosting

A GitHub Actions job (`.github/workflows/publish.yml`) runs the pipeline
every 15 minutes and deploys to GitHub Pages; any failed step stops it
before the deploy, so the last good site stays up. GitHub's own schedule
skips most runs, so a Cloudflare Worker (`cloudflare/trigger/`) is to
start the job on time, with the schedule as a backup (it isn't deployed
yet: see the backlog). The street cache comes from this repo's
`reference` release, rebuilt by the monthly `streets` workflow.

Each snapshot that differs from the last is committed to the orphan
`snapshots` branch, compared by git blob id without a checkout (the
branch grows on most runs). Rejected: Actions artifacts (they expire),
release assets (clumsy for thousands of small files), cloud storage or a
second repo (an account or a token to look after). Details and chores:
[`operating.md`](operating.md).

## Data sources and their terms

From the texts themselves (checked 2026-11-27; not legal advice):

- **SEPTA GTFS**: a "non-exclusive, limited and revocable right to use,
  reproduce and redistribute", "as is"; no attribution required; SEPTA's
  trademarks may not be used commercially. The site is non-commercial
  and says it isn't affiliated with SEPTA.
- **SEPTA alerts API**: no published terms; one request every 15
  minutes.
- **OpenFreeMap**: public websites may use it; free, as is, and may stop
  without notice; automated data collection is forbidden (the page only
  loads tiles as people view them).
- **OpenStreetMap**: credit "OpenStreetMap" and make the ODbL clear; the
  credit may collapse after five seconds, which is when the page closes
  it. The detour paths (`paths.geojson`) and the street cache are
  extracts of OSM published repeatedly, so both are under the ODbL (the
  README and the release description say so).
