# Backlog

Moved verbatim from CLAUDE.md on 2026-11-25. Written from the user's
point of view: "I", "me", "my choice" = the user. Line-level details
may be out of date; the code and tests are the source of truth.

Options and follow-ups not scheduled yet. The plans (`web-plan.md`,
`geography-plan.md`, `ui-plan.md`, `hosting-plan.md`) are done; running
the hosted site is `operating.md`.

Other options, for later:
- ~~**A reliable 15-minute trigger**~~ (built 2026-11-28, my call: a
  Cloudflare Worker, `cloudflare/trigger/worker.js`; setup in
  `operating.md`). On `*/15` GitHub started 3 of ~96 scheduled runs in
  the first day, and none in the first hour on `4,19,34,49`. Not
  chosen: cron-job.org (a form, no code), Google Cloud Scheduler / AWS
  EventBridge (need billing), a crontab here (needs my computer on).
  GitHub's schedule stays as the backup.
- **Detours that end at a terminus or layover** (next up, my call
  2026-11-30): the bus never rejoins, so there's no `Reg Rt`. Real, in
  the 2026-11-30 snapshots: route 47 SB `"..., Right on Oregon Ave Into,
  Whitman Plaza"` (its own terminus); Tinicum `"(Layover on Tinicum
  Blvd, Btwn 89th St & 90th St)"` and `"Layover between 89th &, 90th st
  on Tinicum"`; `"R - Rockwell Ave, (Lay over on Rockwell Ave, at Rhawn
  St.)"`; `"Turn Right Into Holy, Redeemer DR, Recover NB On
  Huntingdon..."`; `"Right on Into Loop"` (parses, never walked). Today
  parse raises on all but the last (an aside, `Into`/`Layover` making a
  step too long or not a street), so only the start dot is drawn. Needs:
  parsing the `Into`/`Layover` ending, a path with no rejoin in match
  (the skipped stretch runs from the start to the route's end) and the
  page drawing it. Paths without `Reg Rt` that end back on the route
  (route 47 NB, `"..., Right on 7th"`) are done: `rejoin_stated`.
- **Route 103's starts aren't placed** (found 2026-11-30, not looked
  into): `"start: no crossing of 'West Chester Pike' and 'Township
  line' within 500 m of the route"` (NB) and the same for `'Darby Road'
  and 'West Chester Pike'` (SB). Their steps parse since `Regular Route`
  counts, so a placed start would draw the path. Those two notices end
  2026-11-30 6pm; they are fixture route 103 #0/#1, so the case stays
  testable.
- **A parse-failure report** (my call, 2026-11-28: later, once more
  snapshots are stored): a command that runs parse over the
  `snapshots` branch and lists each distinct `unknown`/`partial`
  notice once (route, issues, raw text, times seen, first/last seen),
  to drive parser fixes from real errors. Nothing new needs storing:
  every run stores its snapshot.
- **Mobile, round two** (the first pass is `docs/mobile-plan.md`, done
  2026-11-28): testers' feedback once it's live. Not chosen in round
  one: the first load on a slow connection (`network.geojson`, ~1 MB),
  a first-visit hint. Check the safe areas and add to home screen on a
  real iPhone (only emulated so far).
- **Settle parse's open questions** (each is my decision; ask):
  ~~recurring windows ("7am - 4pm Mon thru Fri")~~ (done 2026-11-26:
  `parse/hours.py`, UI plan U8) and message-vs-API mismatches (route
  44 #3, 61 #1): add an issue or not? Flagging makes
  many notices `partial` and changes the pinned `NOT_COMPLETE`.
  Detecting either means parsing message text, which `parse/` doesn't do
  yet. And a `kind` field (reroute / stop closure / relocation; route 6,
  9, BSO findings): changes `model.py`, so flag it first.
- **`source_key` collides for direction twins** (found in W5,
  2026-11-25; my decision): it hashes `(route_id, location_start,
  start)`, so route L1 OWL's EB and WB stop closures at 5th & Market
  (same place, same start) share `a08563ebaa011c5d` (1 pair in 134
  placed dots). The page tolerates it (selecting one highlights both;
  they share a dot), but the URL hash and card selection can't tell them
  apart. Options: add the raw direction to the hash (changes the pinned
  key `661b7024a25d2bbd` and every key across snapshots), or a
  page-side id (`source_key` + index). Parse stage + `model.py`: flag.
- **Use the collected snapshots**: the hosted job stores every changed
  snapshot on the `snapshots` branch (`git fetch origin snapshots`). Run
  parse + match over them and add fixtures for new quirks (then update
  all the pins listed in CLAUDE.md, "Testing habits").
- **Bus Revolution renames (H, L, R, XH)**: the alerts API still uses
  the old names and GTFS doesn't document the new ones, so these
  routes' detours stay "not matched to a route" (decided 2026-11-27:
  leave them until a trustworthy source for the mapping turns up;
  `match/routes.py`).
- **A `septa-detours` command** (`[project.scripts]`): one entry point
  instead of `python -m septa_detours.<stage>`. Not needed while the
  workflow calls the modules.
- **Small follow-ups**: move `alerts.make_client` to a shared
  `ingest/http.py` (OSM uses it too; its docstring says "SEPTA API");
  maybe make `write_bytes_atomic` a wrapper over `write_chunks_atomic`;
  maybe a byte-progress line for the OSM download.
