---
name: detour-debug
description: Find out why a route's detour is missing, misplaced or partial on the map - run the real pipeline on the snapshot, read the notice's issues and match outcome, name the stage that lost it, and propose a fixture. Use when the user reports "why isn't this detour showing/drawn", sends a screenshot of a wrong detour, or names a route whose detour looks wrong.
argument-hint: "<route, e.g. 57 or T1>"
---

# Detour debug

Find the stage that lost or misplaced the detour from real output, not
from reading code first. Never guess a cause: if the output doesn't show
it, say what is unknown.

1. **The snapshot.** Use the one the user saw:
   - local: the newest in `data/raw/alerts/`;
   - live site: its snapshot is on the `snapshots` branch:
     `git fetch origin snapshots`, then
     `git show origin/snapshots:alerts/<stamp>.json > data/raw/alerts/<stamp>.json`;
   - now: `uv run septa-detours ingest` saves SEPTA's current alerts.
2. **Parse and match it**: `uv run septa-detours match data/raw/alerts/<stamp>.json`
   writes `data/processed/detours-<stamp>.json`.
3. **Read the route's entries.** The alerts API's `route_id` is
   `bus_route_<n>`, `trolley_route_<n>` or `rr_route_<x>`, often with the
   old route names (`match/routes.py` maps them):

   ```sh
   jq '[.[] | select(.notice.source.route_id == "bus_route_57") | {source: .notice.source | {location_start, location_end, start, end, message}, notice: .notice | {kind, direction, start_place, issues}, match: (.match | if . then {feed, route_id, shapes: (.shapes|length), start_point, rejoin_point, has_path: (.path != null)} else null end), issues}]' data/processed/detours-<stamp>.json
   ```

   - no entry: the API had no detour for it, or its route_id differs
     (list them: `jq -r '[.[].notice.source.route_id] | unique[]'`);
   - notice `issues`, or `start_place` null: **parse** couldn't read the
     text;
   - `match` null, or no `start_point`: **match** couldn't tie it to the
     route or place it; the top-level `issues` say why.
4. **If it looks fine there, check the export and the page.**
   `uv run septa-detours export site data/processed/detours-<stamp>.json`
   replaces `web/data/` (it may hold an older snapshot: see
   `jq .snapshot web/data/status.json`). Then read
   `web/data/routes/<feed>-<gtfs route_id>.json` (`.detours[]`: `status`,
   `issues`, `start`/`end`, `start_point`) and `.unmatched[]` in
   `web/data/status.json`. A detour that's there with a start point but
   isn't drawn is the page's: check its time window against now, then
   use the headless-check skill.
5. **Report** the stage, the exact issue text, and the raw words that
   caused it. Propose a fixture (`tests/fixtures/alerts/README.md` has
   the copy command and the index to extend) and the test it would
   drive. Adding one changes the pinned sweeps (CLAUDE.md, "Pins break
   on purpose"): ask before adding it, and never edit a fixture to make a
   test pass.
