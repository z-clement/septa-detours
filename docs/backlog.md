# Backlog

Moved verbatim from CLAUDE.md on 2026-11-25. Written from the user's
point of view: "I", "me", "my choice" = the user. Line-level details
may be out of date; the code and tests are the source of truth.

Options and follow-ups not scheduled yet. The plans (`web-plan.md`,
`geography-plan.md`, `ui-plan.md`, `hosting-plan.md`) are done; running
the hosted site is `operating.md`.

Other options, for later:
- **A reliable 15-minute trigger** (pinned 2026-11-28, my call): on
  `*/15` GitHub started 3 of ~96 scheduled runs in the first day; the
  schedule moved to `4,19,34,49` (off the hour's busy minutes). Wait a
  day and count the `schedule` runs (`docs/operating.md`). If they're
  still hours apart, start the workflow from outside GitHub (no computer
  of mine needs to be on): something calls `POST /repos/z-clement/
  septa-detours/actions/workflows/publish.yml/dispatches` with body
  `{"ref": "main"}` every 15 minutes, with a fine-grained token for this
  repo only (Actions: read and write; note its expiry). Options:
  cron-job.org (a form, no code), a Cloudflare Worker with a Cron
  Trigger (the token as an encrypted secret), or Google Cloud Scheduler
  / AWS EventBridge (need billing; overkill). Keep GitHub's schedule as
  the backup: `publish.yml`'s concurrency queues overlapping runs.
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
