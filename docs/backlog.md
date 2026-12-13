# Backlog

Open work, most pressing first within each section. Each entry says what
is missing or wrong, the evidence, and what a fix needs. Entries that
would change `model.py` or the data contract (`export/contract.py`) say
so: every stage depends on those.

Real examples name a snapshot by its stamp. Every snapshot the hosted job
fetched is stored on the `snapshots` branch (`git fetch origin
snapshots`).

## Next

- **Check the moved skipped stretches and start dots by eye.** A
  skipped stretch now begins at the path's first point when there is a
  path (`_skipped` in `match/notice.py`), and a detour's dot in
  `starts.geojson` sits there too (`starts_collection` in
  `export/site.py`). Over the nine local snapshots this changed 26
  detours' stretches and nothing else, so their `bypassed_stops` change
  with them. Route 23 SB (`2026-12-12T171612Z`,
  `#route=bus-23&detour=28fed854562ddd38`) was checked headless and is
  right. Not yet looked at: the five that gained a stretch they lacked,
  routes 17 (Arch & 6th, `2026-12-05T230117Z`), 37 WB (Tinicum & 90th,
  `2026-11-25T025344Z`), 48 (Arch & 7th, `2026-12-12T171612Z`), 49
  (Broad & Chestnut) and 65 (Malvern & Wynnewood, both
  `2026-11-25T025344Z`); and the largest moves, route 5 NB (~600 m),
  route 12 WB (~680 m) and route K (~480 m). Next: export each snapshot
  (`septa-detours match`, then `export site`) and view each detour with
  the headless-check skill; turn any wrong one into a fixture.
- **Check stops and bypassed stops on the live site.** Published: a
  focused route draws its stops from zoom 14 (`STOP_ZOOM`,
  `STOPS_LAYER` in `web/js/mapview.js`; features from `stopCollection`
  in `web/js/detours.js`), dims those detours in effect bypass
  (`bypassedStops`), and a tap opens a popup (`stopText` in
  `web/js/format.js`); a stop takes a click before a skipped stretch or
  path under it, but not before a start or rejoin dot. Export lists
  each detour's `bypassed_stops` (`bypassed_stops` in
  `export/site.py`): its direction's stops within `BYPASS_RADIUS_M`
  (25 m) of the full skipped stretch and more than `BYPASS_END_M`
  (30 m) from either end, so corner stops at the start or rejoin are
  never dimmed (route 31's "Market St & 34th St - FS", 20 m past its
  start, is one that is probably bypassed). On `2026-12-12T171612Z`,
  37 detours list stops, 10 list none, 78 have `None` (no skipped
  stretch). To debug one: `septa-detours export site`, then read the
  detour's `bypassed_stops` against its direction's `stops` in
  `web/data/routes/<key>.json`; check the map with the headless-check
  skill (`#route=bus-2&detour=823bdf3270aa2cfb`, 17th & Cecil B Moore,
  dims six 17th St stops). Next: look over the live site for wrongly
  dimmed or missing stops, and turn any into a fixture-driven test in
  `tests/export/test_site.py` (`bypassed_stops` section).
- **septa-live reads schema version 11.** The contract is at 12 (each
  detour's `bypassed_stops`). septa-live (`~/Projects/septa-live`,
  `PLAN.md` step 7) reads stops from phldetours.fyi and needs updating
  to accept 12.
- **The map key has no row for a bypassed stop.** A focused route dims
  the stops its detours in effect bypass (`bypassedStops` in
  `web/js/detours.js`), and only the stop's popup says why. The key's
  rows (`legendRows`) are redrawn from overview data in `main.js`
  (`updateLegend`), which doesn't have the route file; a row needs
  `renderFocus` to pass whether any stop is dimmed, as `showsClosure`
  does for closed stops.
- **A street OSM doesn't have fails silently.** A misspelt step street
  matches no OSM way, so match finds no rejoin and no path, and the map
  shows only the start dot. No issue says why: `match_notice` leaves
  `rejoin_point`, `path` and `skipped` `None` without one. Example:
  route 2's "Left on Frances" for Francis St (`2026-12-12T171612Z`, now
  in `WORD_ALIASES`). Known but not yet aliased: `Ben Franklinn Pkwy`
  (route 32 #2). Next: over the stored snapshots, list each step and
  location street that `StreetLookup.matches` finds nothing for, then
  fix each one with a `WORD_ALIASES` entry and its `ALIAS_EVIDENCE` pair
  (`tests/match/test_streets.py`), or through `OSM_NAME_ALIASES` when OSM
  spells the whole name differently. Then consider a match issue such as
  `"path: no street 'Frances' in OSM"`; first check how export and the
  page show a `Detour`'s issues (`Detour.issues`, not the notice's
  `status`).
- **Detours that end at a terminus or layover.** The bus never rejoins
  its route, so the message has no `Reg Rt`. Examples from the
  `2026-11-30` snapshots: route 47 SB `"..., Right on Oregon Ave Into,
  Whitman Plaza"` (its own terminus); `"(Layover on Tinicum Blvd, Btwn
  89th St & 90th St)"`; `"Layover between 89th &, 90th st on Tinicum"`;
  `"R - Rockwell Ave, (Lay over on Rockwell Ave, at Rhawn St.)"`; `"Turn
  Right Into Holy, Redeemer DR, Recover NB On Huntingdon..."`; `"Right
  on Into Loop"`. Parse rejects the steps of all but the last (an aside,
  or `Into`/`Layover` making a step too long or not a street), so only
  the start dot is drawn; the last parses but is never walked. Needs:
  parsing the `Into`/`Layover` ending; in match, a path with no rejoin
  whose skipped stretch runs from the start to the route's end; and
  drawing that on the page. Likely a model and contract change. (Paths
  without `Reg Rt` that do end back on the route already work:
  `DetourNotice.rejoin_stated`.)
- **Deploy the trigger Worker** (`cloudflare/trigger/worker.js`; steps
  in `operating.md`, "Setting up the trigger"), then check that it keeps
  the site fresh. GitHub's own schedule stays as the backup, but it is
  unreliable: on `*/15` it started 3 of about 96 runs on its first day.

## Matching

- **Route 103's starts aren't placed**: `"start: no crossing of 'West
  Chester Pike' and 'Township line' within 500 m of the route"` (NB),
  and the same for `'Darby Road'` and `'West Chester Pike'` (SB). Not
  looked into yet. Their steps parse, so a placed start would also draw
  the path. Fixture: route 103 #0 and #1.
- **Two-step detours** ("via Harbison Ave, Right on Frankford"): the
  last street starts at the start crossing, which is already on the
  route, so the message doesn't say where the bus gets back on. No
  rejoin, path or skipped stretch is drawn (5 cases in
  `2026-11-25T121123Z`). Option: the route between the start and the
  last street's next crossing with it.
- **Two turns aren't checked** against the route's direction: the
  first turn, off the route, when the start is on the route; and the
  turn onto a one-node last leg. (The first turn is checked when the
  start is off the route and the path has a lead-in.)
- **Streets that don't meet in OSM**: a leg whose street never shares a
  node with the next one gets no path (16 notices in the stored
  snapshots). Not looked into one by one. Examples: `S Penn Sq` and
  `JFK Blvd` (routes 2, 49 and MFO parade detours); `31st St` and
  `34th St` (routes 38, 43: parallel streets, likely a missing step);
  `Ben Franklinn Pkwy` (a typo); `Mall Blvd` then `Into The Mall`
  (routes 92, 124).
- **The last street fails after a working walk**: route 7, 27, 32 and
  48's parade detours (`2026-11-25T121123Z`) walk every street but the
  last (`Right on Pennsylvania Ave` or `Right on Hunting Park Ave`) and
  find no rejoin. Not looked into yet; their twins with a shorter
  message are drawn.
- **PNC Center trips (routes 108, 115) draw no path.** SB "Via
  Tinicum, Right on 89th, Left on Tinicum": the turn-off and the rejoin
  are the same crossing (Tinicum's loop at 89th St), so nothing says
  how far the bus goes. NB "Right on 90th": Tinicum & 90th isn't within
  30 m of the NB shapes, so no turn-off. Fixture: route 108 #2 and #3,
  with the `tinicum` street excerpt.
- **A wrong nearest crossing before the last turn**: each street is
  walked to its nearest crossing with the next, and only the turn onto
  the last street is retried at a further crossing (`_walk_further` in
  `match/path.py`). A street without a type in the alert matches any
  type in OSM (`"Washington"` is also `South Washington Square`), so an
  earlier turn can land on the wrong street too, and the path fails.
  None seen yet. Retrying there has a weaker check (no "leads back to
  the route"), so it needs real examples first.
- **Untested: last two streets that cross twice**, one crossing off the
  route, in a path whose message doesn't end in `Reg Rt`.
- **Bus Revolution renames (H, L, R, XH)** stay "not matched to a
  route": the alerts API still uses the old names, and GTFS doesn't say
  which old route became which new one (`match/routes.py`). Waiting for
  a trustworthy source of the mapping. Evidence so far: L -> 51 is
  strong (51 serves both ends of L's detour), R -> K weak (one shared
  stop), H unknown.
- **Detours on some trips only**: route 24 #0 ("Gloria Dei Tower/Manor,
  Trips Only") and route 68 #2 ("Express Trips Only") are matched as if
  every trip in that direction were detoured, and the page doesn't say
  otherwise. Needs: parsing the scope, then naming it on the card (or
  matching the trips).
- **Closed stops at their stops.** A stop closure is marked at the
  intersection SEPTA names. Placing each closed stop itself (from
  `stops.txt`) may not be needed: closures are signed at the stop, while
  detours aren't.
- **Match speed, what is left.** Each street's matches and graph are
  built once per run (`match/lookup.py`). The rest of the time on a
  122-detour snapshot is roughly: `street_graph` about 1.4 s for 124
  distinct builds, `find_crossings` about 0.6 s over 379 calls (cacheable
  by the pair of way sets), and `split_shared_ways` about 0.4 s. Only
  worth doing if `match` becomes slow again.
- **Untested: the edges of `_in_box`** (`geo.py`). Its comparisons are
  inclusive, so a point exactly on the west, east, south or north edge
  counts as inside, but turning any one `<=` into `<` passes every test.
  Through `NearLine.is_near`, its only caller, the edges can't show:
  `widened_box` puts each edge more than the radius from the line, so a
  point on one fails the distance check either way. Pinning them needs a
  test of `_in_box` itself, with a point exactly on each edge.

## Parsing

- **Message and API times that disagree**: route 44 #3's message ends
  11/23, its API end is 11/24 11:59 PM; route 61 #1's message says
  5:30pm, its API end 5:00 PM. The API wins, silently. Open question:
  add an issue? That makes such notices `partial` and moves the pinned
  `NOT_COMPLETE`.
- **`source_key` collides for direction twins.** It hashes `(route_id,
  location_start, start)`, so route L1 OWL's EB and WB stop closures at
  5th & Market share one key. The page copes (selecting one highlights
  both; they share a dot), but the URL hash and card selection can't
  tell them apart. Options: add the direction to the hash (a model
  change that changes every key), or a page-side id (`source_key` plus
  an index).

## Export

- **A skipped stretch can be cut around a loop.** `cut_along`
  (`export/simplify.py`) cuts the stretch from the drawn route line at
  the points nearest its two ends; where the line passes an end twice,
  which pass is nearest can turn on float rounding. Bus 96's stretch in
  `2026-11-27T160311Z` (`488705e67d55da63`) was drawn 4.6 km around a
  loop for a 2.1 km stretch until a rounding change happened to pick the
  other pass. Option: of the possible cuts, keep the one whose length is
  closest to the match stage's stretch, or draw that stretch itself when
  none is close.
- **A detour with a path but no start point gets no dot.**
  `starts_collection` (`export/site.py`) draws a dot only for a detour
  with a `start_point`, though the dot's position now comes from the
  path when there is one. Routes 49 (Broad & Chestnut) and 65 (Malvern
  & Wynnewood) in `2026-11-25T025344Z` have a path from the turn-off and
  a skipped stretch, but their start isn't placed: the map draws both
  lines with no dot, and the sidebar lists them as not placed (it tests
  `start_point === null` in `web/js/sidebar.js`). A decision for the
  user: give them a dot at the path's first point, which also changes
  the sidebar's grouping and the `placed` count in `status.json`, or
  leave them. Either way, check how `detourBounds` (`web/js/detours.js`)
  frames them.
- **The start dot can sit up to 30 m along the street from the corner.**
  The path's first point is the lead-in's end: the node of the `via`
  street nearest the start within `REJOIN_RADIUS_M` (30 m) of the shape
  (`walk_lead_in` in `match/path.py`), not the corner where the bus
  turns off. Route 23 SB's dot sits a few metres down Germantown from
  10th. Option: project that point onto the shape for the dot. Cosmetic.
- **Export speed depends on the runner's cores.** `route_shapes`
  (`export/site.py`) prepares each route direction in a thread pool of
  the default size, which grows with the core count. Measured for
  `route_shapes` alone: about 2.4 s on 16 cores, 2.8 s on 4, 4 s on 2 and
  6.6 s on 1. Peak memory for `export site` is about 445 MB on 4 cores
  and about 660 MB on 16. If the hosted job's export slows down or runs
  short of memory: cap the pool (`max_workers`), or cache `route_shapes`'
  result. It depends only on both feeds' `trips.txt` and `shapes.txt` and
  the constants `DETAIL_TOLERANCE_M`, `COVERING_TOLERANCE_M` and
  `COORDINATE_DECIMALS`, so key the cache on a hash of those files' bytes
  plus a version constant (bumped when the code changes), not on
  `feed_version` alone.

## Data

- **A parse-failure report**, once more snapshots are stored: run parse
  over the `snapshots` branch and list each distinct `unknown` or
  `partial` notice once (route, issues, raw text, times seen, first and
  last seen), to drive parser fixes from real failures.
- **Fixtures from the stored snapshots**: run parse and match over them
  and add a fixture for each new quirk, then review and update the pins
  (`CLAUDE.md`, "Testing habits").

## Page

- **Mobile, round two**: testers' feedback on the live site. Not done
  yet: a faster first load on a slow connection (`network.geojson` is
  about 0.7 MB, 130 KB gzipped) and a first-visit hint. To check on a real phone (only
  emulated so far): the notch and landscape insets, and the location
  prompt on load.
- **iOS 26 status-bar blur**: a home-screen install blurs a band below
  the status bar. The current fix (`#top-edge`, 44 px taller than the
  inset when installed) isn't confirmed on a phone yet. If it works,
  decide what the band shows (the site name?) and leave room for it in
  the map's fit padding.
- **Saved routes on a real phone** (only emulated so far): that a
  home-screen install opens on them. iOS may keep an installed app's
  storage apart from Safari's, so routes saved in Safari would need
  saving again inside the app; if so, say so where the stars are.
- **Saved routes, small gaps.** A saved route with no detours shows on
  the filtered map only as the faint network line, easy to miss. The
  "saved in this browser" note shows only on a route's panel, not when
  starring from the list. Each row's star is its own Tab stop, doubling
  the list's stops (a roving tabindex would fix it).
- **The search placeholder is cut off on phones** beside "Modes · 4"
  ("Search routes: 21, Market, o").
- **New layers**: live vehicles and rail status, each fed by a new
  contract file (stops: see "Publish stops" under Next). Live vehicles
  need data every 15-30 s, which a static build can't give: a live
  endpoint or proxy outside the static files (check first whether
  SEPTA's API sends CORS headers).
- **TypeScript + Vite**, when plain modules no longer fit. Likely
  triggers: live vehicles (frequent re-renders), or MapLibre 6 (ESM
  only, so it needs bundling). Each module becomes a `.ts` file, the
  `node --test` tests move to Vitest, and MapLibre comes from npm; the
  data contract doesn't change.

## Tooling

- **The street cache upload during a publish run.** `streets.yml`
  replaces the `reference` release's asset with `gh release upload
  --clobber`, while `publish.yml` may be downloading it (the two
  workflows have different concurrency groups). Whether `--clobber`
  removes the old asset before the new one is up is unverified. If it
  does, a `publish` run in that moment fails once (curl's `--retry`
  doesn't retry a 404), and the last good site stays up. Needs: checking
  `gh`'s behaviour, and if there is a gap, uploading under a new name and
  switching to it, or a shared concurrency group.
- **Make ty blocking in CI.** `src/` has no diagnostics; the tests have
  25 (`test_model.py` 18, mostly fields passed as `**dict`;
  `test_notice.py` 3; `test_gtfs.py` 3; `test_geojson.py` 1). Fix them,
  then drop `continue-on-error` from `test.yml`'s ty step.
