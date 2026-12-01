# Cleanup plan

An audit of the whole repo (2026-11-30, at commit `cc0e864`), to make it
read well as a public project. Work through it item by item, tick each
one (`[x]`, and a line in the "Done log"), and delete this file once
every item is done or moved to `backlog.md`.

## Where things stand (for a fresh session)

Updated 2026-12-01 at commit `41bd465`. Done: the decisions, C1-C3,
D1-D9, O2-O4, R1-R7, R9-R14, T1-T5, V1-V4 (see the "Done log").
The working rules are in `CLAUDE.md`; the commands in
`docs/development.md`; how it works in `docs/architecture.md`.

- **Pushed through `e2b2c36`** (the plan update before T3; the user
  pushes; `git status` shows what's local). The hosted run after T2
  (`uv run septa-detours`) passed. The first push of T5 runs the
  workflows on commit-pinned actions: check `test` and the next
  `publish`. Still to check:
  `docs/architecture.md`'s Mermaid diagram renders on GitHub.
- **Checks now:** ruff clean; 1886 pytest, 228 node tests; `uv run ty
  check` 25 diagnostics, all in tests (the audit's 52 included 6 in
  `src/`, now fixed; removed tests took most of the rest).
- **Golden baseline:** before touching code, take one at `HEAD` with
  `bash tools/golden.sh <scratchpad>/golden/base` (about 3.5 min; it
  needs the real data in `data/`), then after the change run it again
  and `diff -r` the `match`, `site` and `deploy` folders. Output is
  deterministic (`generated_at` masked). Every refactor has been
  byte-identical except R5's second commit, whose change in output the
  user accepted (see its Done log line).
- **Next, in order:** O1; R8 last; R15 optional. Finally delete this file and the "cleanup in progress" note
  in `CLAUDE.md`. The D5 grep under "Finding things" now finds only
  example dates, route names (M1, D1, D2) and "decided in `site.py`".
- **How the edits have been made:** small Python scripts in the
  scratchpad that apply exact `(old, new)` replacements, each asserted
  to match once, and write nothing unless all apply. When a file is
  rewritten, build it by slicing the old text rather than retyping, and
  check `grep -nP '[^\x00-\x7f]' <file>` afterwards: retyping turns
  `\u2013`, `\u00a0`, `\u0662` escapes into literal characters. New
  logic gets a scratch mutation runner (`CLAUDE.md`, "Testing habits").
- **Cadence:** one item (or one package of a big item) per commit; the
  user has been asking for several commits in a row, then a summary.

Baseline at the audit: `ruff check` and `ruff format --check` clean;
1883 pytest and 225 node tests pass; `uvx ty check` reports 52
diagnostics. A cleanup item must leave all of that at least as good.

Line numbers are as of `cc0e864` and will drift; the greps under "Finding
things" re-locate them.

## Background

The project began as a learning project, built step by step with Claude
under close review. Its docs, comments and docstrings were written as a
development journal: decision dates, plan step IDs, "my call", real-data
counts, and tutorial-style explanations. It is now a public repo with a
live site (https://z-clement.github.io/septa-detours/) and an MIT license,
so everything in it should be written for an outside reader: someone who
finds it on GitHub, wants to understand it, run it, or contribute.

The logic works and is well tested. This plan changes presentation,
duplication and structure, not behaviour.

## How agents should work on this project

The rules below are now in `CLAUDE.md` (item D7), with the decisions
below applied.

### Keep

- **Stage boundaries.** Stages talk only through `model.py`
  (`DetourNotice`, `Detour`); flag any change to it. Shared non-stage
  modules (`gtfs/`, `streets/`, `io.py`, `geo.py`) never import a stage.
- **Never guess.** Ambiguous input becomes `None` plus an issue. A wrong
  map is worse than an incomplete one.
- **Real fixtures drive tests.** Never edit a fixture to make a test pass.
- **Small, focused commits**, one cleanup item (or a part of one) each.
  Run `uv run ruff check . && uv run ruff format --check .`,
  `uv run pytest`, and
  `node --test web/test/*.test.js cloudflare/trigger/*.test.js` before
  every commit. Claude may commit each tested increment; never push.
- **Ask before adding a dependency**, and say so before changing anything
  outside the item at hand.
- **The data notes in `CLAUDE.md`** (GTFS traps, alerts API quirks, OSM
  naming). They are real domain knowledge and still accurate.

### Change: how code and docs are written

- **No history in code.** No dates, "decided", "my call", "the user's",
  plan step IDs (`U5b`, `M7`, `D2`, `W5`), or "tier A/B/C". If a reason
  isn't obvious from the code, state it in the present tense. Call the
  tiers what they are: *start point* (A), *rejoin and skipped stretch*
  (B), *detour path* (C).
- **Docstrings:** a one-line summary, then only what a caller needs:
  arguments that aren't self-explanatory, return shape, raised errors, and
  edge cases that change behaviour. No tutorials (how an atomic rename
  works), no real-data counts ("19 of 140 entries"), and no open questions
  (those go in `backlog.md`). Keep a short reason when a choice looks
  wrong without it (e.g. why `_is_before` compares in UTC).
- **Comments** say why, not what. "Duplicated on purpose" means: remove
  the duplication instead.
- **Doc voice:** neutral, present tense. Drop the "written from the
  user's point of view: I/me = the user" convention.
- **One home for each fact.** Commands: the README (or
  `docs/development.md`), with `CLAUDE.md` linking there. The data
  contract: `export/contract.py`. Status and next steps: `backlog.md` (or
  GitHub issues), not `CLAUDE.md`. History: `git log` and `docs/history/`.
- **Commit subjects:** `area: summary`, lowercase area (a package name, or
  `docs`, `web`, `ci`, `deps`).
- **Process with the user:** work item by item, explain what changed and
  why, and stop for review after each commit.

### Target shape for `CLAUDE.md` (item D7)

About 100 lines: a one-line description of the project; the working rules
above; the architecture (three stages, the shared modules, the
model-boundary rule); the data notes; short testing habits; and pointers
to the README (commands), `docs/architecture.md`, `docs/operating.md` and
`docs/backlog.md`. Leave out "Current state", "Next", the repo layout (the
README has it), and anything that goes stale with each commit (test
counts, the ty diagnostic count).

## Decisions (settled 2026-11-30)

1. **Review cadence:** stop for review after each commit. One cleanup
   item is one commit; a big item (V1, D5) is one commit per package.
2. **Mutation checks:** only for new logic (new helpers such as
   `paths.py` or a shared projection). A pure refactor must pass the
   existing tests unchanged, and its real pipeline output must be
   byte-identical: run `tools/golden.sh` (local, gitignored) before and
   after and diff (see "Checking a refactor" below). A doc or comment
   edit needs neither.
3. **Old plans and notes (D3):** condense what is still true into
   `docs/architecture.md` (and one-line reasons beside constants), move
   open items to `backlog.md`, then delete the plans and notes. Git
   keeps them.
4. **`export route` (R4):** remove it.
5. **Geometry (R5):** keep pyproj (EPSG:2272) in `match/skipped.py`;
   the equirectangular uses share one forward/inverse helper in `geo.py`,
   only where real output stays byte-identical (ask before accepting any
   change in output).
6. **Model defaults (C1):** keep the defaults (no model change); fix the
   docstrings to give the real reason, and make `read_detours` say what
   actually happens to missing and unknown fields.
7. **Snapshots (O2):** stay on the `snapshots` branch; the README tells
   contributors to clone with `--single-branch`.
8. **Backlog:** stays in `docs/backlog.md`.
9. **Dev tools:** add ty to the dev group (pinned) with a `[tool.ty]`
   config, fix the `src/` diagnostics, and run it in CI as a
   non-blocking step (T1). The Worker stays pasted into the dashboard;
   `operating.md` says so plainly (O3).
10. **`ingest store` (C2):** reword the rule instead of moving code:
    ingest fetches raw data and stores it untouched (in `data/raw/` and
    on the `snapshots` branch), with no parsing.
11. **Scope:** T2 (the `septa-detours` command) and O1 (a street-cache
    workflow) are part of this cleanup. O4 was chosen, then dropped once
    its cost showed (27 functions bind a default path; 22 tests chdir
    into a temporary repo and would need a call-time root): keep "run
    from the repo root" and state it once in the README.

### Checking a refactor

`tools/golden.sh <out_dir>` copies the working tree (without `.git`,
`.venv` and data) into `<out_dir>/copy`, links the real inputs
(`data/raw/`, `data/gtfs/`, the street cache) into it, installs it as the
hosted job does (`uv sync --locked --no-dev`, `UV_NO_SYNC=1`), and runs
`septa-detours match` and `export site` on every snapshot in
`data/raw/alerts/`, then `export deploy` (so it needs T2's command: a
baseline of an older commit needs `python -m` instead). It collects the outputs in `<out_dir>/{match,site,deploy}`,
with `generated_at` masked, and never touches the real `data/processed/`
or `web/data/`. `--streets` also rebuilds the street cache from the OSM
extracts. Take a baseline before a refactor, run it again after, and
`diff -r` the two; about 3.5 minutes per run.

## Findings

Severity: **H** worth doing; **M** a clear improvement; **L** polish.

### D: docs and repo presentation

- [x] **D1 (H) The README sends readers to `CLAUDE.md` for commands**
  (`README.md:93-94`). Fix: put the full command reference (each command
  with what it reads and writes) in the README or a new
  `docs/development.md`; `CLAUDE.md` links to it.
- [x] **D2 (H) Commands are documented in four places:** `CLAUDE.md`
  "Commands", the README, `docs/operating.md`, and the module docstring
  of each `__main__.py` (ingest, gtfs, streets, match, export). Fix: one
  reference (D1). `__main__` docstrings keep usage, output and exit codes
  only (`--help` covers the rest); `operating.md` links to the reference
  rather than repeating it. Since T2, the docstrings' usage lines still
  say `uv run python -m septa_detours.<package>`: write
  `uv run septa-detours <package>`. Also `publish.yml`'s header comment
  ("see CLAUDE.md, Commands") and `test.yml`'s ("The same commands as
  CLAUDE.md") point at the reference's new home.
- [x] **D3 (H) `docs/` is mostly history:** about 4,600 lines. The five
  plans are all done (`web-plan.md` 579 lines, `ui-plan.md` 289,
  `hosting-plan.md` 239, `geography-plan.md` 189, `mobile-plan.md` 104),
  and `notes/` is about 2,450 (`export-and-web.md` alone is 1,186). Notes
  cite removed things (`export detours`; "Next steps: docs/web-plan.md")
  and say they are "written from the user's point of view". Fix (see
  decision 3): write `docs/architecture.md` (the pipeline, the files
  passed between stages, the geometry approach, the never-guess rule, key
  design choices as short present-tense bullets), then archive or delete
  the plans and notes. Real-data facts that justify a threshold (e.g. the
  500 m crossing radius) become a one-line reason beside the constant.
  This includes `docs/notes/README.md`'s "Progress before..." section.
- [x] **D4 (M) No architecture overview** beyond three bullets in the
  README. Fix: a small Mermaid diagram (GitHub renders it) in the README
  or `architecture.md`: ingest -> `data/raw/` -> match (parse + match) ->
  `data/processed/detours-*.json` -> export site -> `web/data/` -> `web/`
  -> Pages.
- [x] **D5 (M) Plan jargon in code:** about 120 matches for tier names,
  plan step IDs, dates and "decided" across `src/` and `web/` (grep
  below). Fix: as the writing rules say. Combine with V1, one package at a
  time.
- [x] **D6 (M) `backlog.md` is stale.** Line 57 asks for a `kind` field,
  which shipped (`model.NoticeKind`, `parse/kind.py`). Finished items stay
  in, struck through (line 12; 22 `~~` across `docs/`). The header says
  "Moved verbatim from CLAUDE.md ... from the user's point of view". Fix:
  remove finished items, use a neutral voice, and keep one short entry per
  open item. Absorb `CLAUDE.md`'s "Next" here.
- [x] **D7 (M) `CLAUDE.md` is a status log** ("Current state", "Next",
  test and ty counts); 16 commits are titled "Update(d) CLAUDE.md". Fix:
  rewrite it to the target shape above, after decisions 1 and 2.
  Left for later items: its temporary "repo layout and commands" section
  goes when D1 and D8 move them to the README; its `docs/notes/` pointer
  becomes `docs/architecture.md` in D3, and then its "Architecture" and
  "Stack" sections can shrink to the rules and point there.
- [x] **D8 (L) Gaps in the README.** "Layout" leaves out `cloudflare/`, and
  the test commands (`README.md:88`) skip
  `node --test cloudflare/trigger/*.test.js`, which CI runs.
- [x] **D9 (L) `operating.md` lists the Worker under "What runs"**, but
  line 77 says its token is "_not yet created_" (it isn't deployed yet).
  Fix: mark it as not deployed until it is.

### R: redundant or unnecessary code

- [x] **R1 (H) Data paths are defined in 12 places, with 4 duplicates:**
  - `data/raw/alerts`: `ingest/alerts.py:30`, `match/__main__.py:44`
  - `data/processed`: `match/__main__.py:47`, `export/__main__.py:78`
  - `data/raw/osm`: `ingest/osm.py:33`, `streets/cache.py:30`
  - `data/raw/gtfs`: `ingest/gtfs.py:33`, `gtfs/unpack.py:26`
  - single definitions: `gtfs/load.py:23`, `streets/cache.py:23`,
    `export/write.py:28`, `export/__main__.py:80`

  The "duplicated on purpose" comments (`match/__main__.py:42`,
  `export/__main__.py:76`) exist to keep stages from importing each other.
  Fix: a shared, non-stage `src/septa_detours/paths.py` (like `io.py`)
  holding every default path; add it to the shared-modules list in
  `CLAUDE.md`. Also see O4.

  Also: `streets/__main__.py:30` imports `GEOFABRIK_REGIONS` from
  `ingest/osm.py`, so a shared module imports a stage. The region names
  decide the extract file names, so they belong in `paths.py` too.
- [x] **R2 (H) The snapshot name is defined four times.** The regex is at
  `export/site.py:59`, `match/__main__.py:50` and `ingest/store.py:29`;
  the `detours-` variant at `export/__main__.py:83`. The `strftime`
  format is at `ingest/alerts.py:42` and `export/site.py:60`. Tests exist
  only to check that copies agree (`tests/test_site.py:151` and `:1538`).
  Fix: one definition in `paths.py` (the format, the regex, and
  name <-> time helpers); delete the agreement tests. (Done, with the
  extract and GTFS release names, which had the same writer/reader
  copies. `test_site.py:151` is R3's `_SAFE_ROUTE_ID` check, not a
  snapshot one: it stays for R3.)
- [x] **R3 (H) `_SAFE_ROUTE_ID` appears twice within one stage**
  (`export/site.py:56` and `export/write.py:33`). The `write.py` copy is
  used only by `route_geojson_path`, so R4 removes it; otherwise import
  it. Also, `_ROUTE_FILE` (`write.py:48`) hardcodes `bus|rail`; derive it
  from `gtfs.load.ALL_FEEDS`. (R4 removed the `write.py` copy. Left:
  `_ROUTE_FILE` still repeats the route-id characters and hardcodes the
  feeds. Plan: a public `site.is_route_key()` built on `_SAFE_ROUTE_ID`
  and `ALL_FEEDS`; `write.py` checks for `<route key>.json`.)
- [x] **R4 (M, decision 4) Remove the `export route` debugging command.**
  It covers: the `route` subcommand and `export_route` in
  `export/__main__.py`; `join_route_lines`, `route_properties` and
  `route_feature_collection` in `export/geojson.py`; `route_geojson_path`,
  `write_geojson` and `_SAFE_ROUTE_ID` in `export/write.py`; their tests in
  `test_export_main.py`, `test_geojson.py` and `test_write.py`; and
  `CLAUDE.md:157-158`. Watch for: `_encode_json`'s docstring points at
  `write_geojson`'s steps, so move that explanation. `line_feature`,
  `point_feature` and the GeoJSON `TypedDict`s stay (`site.py` uses them).
- [x] **R5 (M, decision 5) Four ways to project lon/lat to metres:**
  `geo.distance_to_line_m`; `export/simplify.py` `_to_metres` (~113) and
  `_x_scale`/`_flat`/`_unflat` (~284-302), two in one file;
  `streets/cache.py:144` with its own constants; and pyproj EPSG:2272 in
  `match/skipped.py`. Fix: one local-projection helper in `geo.py`
  (forward and inverse) for all the equirectangular uses. Watch for:
  pinned float outputs; a different operation order can shift the last
  digits, so compare whole outputs before and after. (Done:
  `geo.LocalProjection`, used by `distance_to_line_m` and all of
  `simplify.py`. `streets/cache.py` keeps its own constants: they are
  ellipsoid-safe so the bbox margin is never short. `metres_between`
  keeps its formula. Moving `distinct_pieces`/`cut_along` onto it changed
  the output; accepted, and the fragility it showed is in `backlog.md`.)
- [x] **R6 (M) Docs contradict the code on shapely.**
  `match/__init__.py:6` says shapely/pyproj live in `match/` "and nowhere
  else"; `CLAUDE.md` "Stack" says the same; but `export/simplify.py:14-16`
  imports shapely. `geo.py:6` says to use EPSG:2272 "if real precision is
  ever needed", and `skipped.py` already does. Fix with R5: state the rule
  as it really is. (`CLAUDE.md` is fixed, in D7, and `match/__init__.py`
  and `gtfs/__init__.py` and `geo.py` in V1.)
- [x] **R7 (M) JS geometry duplication.** `web/js/routes.js:232-238`
  (`metresBetween`) hardcodes `6371008.8`, while `near.js:9` exports
  `EARTH_RADIUS_M`. `format.js:10` (`METRES_PER_MILE`) and `near.js:12`
  (`NEAR_MAX_M`) are both `1609.344`. Fix: a pure `web/js/geo.js` (the
  constants, `metresBetween`, `distanceToLineM`), mirroring `geo.py`, with
  `web/test/geo.test.js`.
- [ ] **R8 (M) `web/js/main.js:100-657` is one 557-line `main()`** with
  about 30 closures and about 10 `let` variables outside `state.js`.
  Candidates to extract: sheet dragging (`startDrag`, `moveDrag`,
  `endDrag`), the nearby-routes cache (`nearFor`), the update check
  (`checkForUpdate`), URL hash syncing (`readHash`, `writeHash`,
  `hashFocus`) and sharing (`shareRoute`). Pure parts get node tests; DOM
  parts are checked by eye or with the headless tools (`tools/`,
  gitignored; usage in each script's header). This is the riskiest
  item: do it last, in steps.
- [x] **R9 (L) The "detour ... is on unknown route" check appears three
  times** in `export/site.py` (`route_catalog` ~199, `starts_collection`
  ~589, `_detour_lines` ~655). Fix: one helper.
- [x] **R10 (L) `find_latest_snapshot` (`match/__main__.py`) and
  `find_latest_detours` (`export/__main__.py`) are the same function**
  with a different pattern. Fix: one helper in `paths.py`.
- [x] **R11 (L) `io.write_bytes_atomic` repeats `write_chunks_atomic`'s
  body.** Fix: `write_chunks_atomic([content], path)`.
- [x] **R12 (L) `export/site.py:29` imports the private
  `geojson._css_color`.** Fix: make it public (`css_color`).
- [x] **R13 (L) `skipped_collection(shapes=None)`**
  (`export/site.py:599-628`): only tests call it without `shapes`. Fix:
  make `shapes` required.
- [x] **R14 (L) `ingest/alerts.make_client` is also used for OSM and GTFS
  downloads**, and its docstring says "SEPTA API". Fix: move it to
  `ingest/http.py`. (Done as `ingest/client.py`: a module named `http`
  shadows the standard library's when its folder is first on the path.)
- [ ] **R15 (L, optional) `simplify_line` is a hand-written
  Douglas-Peucker** in a module that already imports shapely. Shapely's
  `simplify(preserve_topology=False)` is the same algorithm, but the
  result must stay an exact subset of the input points, and the tests pin
  tie-breaking and the "exactly at tolerance" rule. Swap only if that
  falls out cleanly; otherwise leave it.

### V: verbosity

- [x] **V1 (H) Docstrings outnumber code:** about 3,460 docstring lines
  against about 2,900 code lines in `src/`; JS files are 30-50% comment
  lines. Worst cases:
  - `parse/text.py`: a 26-line docstring on a one-line body
  - `io.py`
  - `export/write.py` `route_geojson_path`'s "Decisions:" list
  - `match/notice.py` `match_notice` (~40 lines)
  - `parse/notice.py` `parse_detour`'s "Decisions this function owns"

  Fix: apply the writing rules, one package per commit (`parse/`,
  `match/`, `export/`, `ingest/`, `gtfs/` + `streets/`, `model.py`, the
  shared modules, then `web/js/`, `web/css/` and `index.html`). Do it
  after R1-R4 so you don't trim code that is about to be deleted.
  Progress: all done, `src/` and the page. (The page's pass also found
  `data.js` still naming the `python -m` commands; fixed.)
- [x] **V2 (M) 22 `# noqa: T201` comments on CLI `print`s.** Fix: add
  `"src/**/__main__.py" = ["T201"]` to `[tool.ruff.lint.per-file-ignores]`
  and remove them. Review the remaining `noqa`s (`DTZ001`, `DTZ007`,
  `PT011`) one by one.
  (Reviewed: `parse/times.py`'s DTZ007 is gone (the zone is attached in
  the same expression). Kept: `ingest/osm.py`'s DTZ007 (a calendar-date
  check, no zone), and `gtfs/__main__.py`'s DTZ011: `gtfs check` uses the
  machine's date, UTC on the runner, while `ingest gtfs` uses New York's,
  so the end-date warning can come a few hours early or late; harmless.
  The tests' DTZ001 and PT011 are deliberate.)
- [x] **V3 (M) Coordinate types are written inline about 45 times**
  (`Sequence[Sequence[float]]` 19 times, `Sequence[Sequence[Sequence[float]]]`
  10, `tuple[float, float]` 13, ...). Fix: `Point`/`Line` aliases in
  `geo.py`, related to `export/geojson.Position`. In `model.py`:
  - `RouteMatch.path` repeats `SkippedStretch.line`'s type: add a shared
    alias.
  - `StartPoint` restates the lon/lat bounds that `Longitude`/`Latitude`
    (defined just below it) already give.
  - `StartPoint` is also the type of `rejoin_point`: rename it (e.g.
    `RoutePoint`).

  These are model changes, so flag them. The class name isn't in the JSON;
  the field names are. (Done: `Longitude`, `Latitude`, `Polyline` and
  `RoutePoint` in `model.py` (and `RoutePointObject` in the contract);
  `geo.LonLat` and `geo.Line`. `tuple[float, float]` stays: flat-metre
  pairs or hashable tuples, exact as written.)
- [x] **V4 (L) Stale or speculative docstrings:**
  - `ingest/__main__.py:17-18` talks about a future `septa-detours fetch`
    CLI. (Done in D2.)
  - `parse/notice.py:73-74` gives an issue order that leaves out the
    `hours:` issue. (Done in V1, `parse/`.)
  - `parse/notice.py:103-105` says route steps are used by tier B, but
    the detour path (tier C) uses them too. (Done in V1, `parse/`.)
  - `gtfs/shapes.py` `shape_coordinates`: "and return in order" (a
    typo), and it doesn't say that duplicate `shape_pt_sequence` values
    (invalid GTFS) keep an arbitrary order (from `notes/gtfs.md`). (Done
    in V1, `gtfs/`.)

### C: consistency

- [x] **C1 (M, decision 6) `model.py` contradicts itself.** `read_detours`
  says files from an older model "fail loudly" (`model.py:419-421`), yet
  six fields have defaults so that older files still read: `rejoin_stated`
  (250), `kind` (252), `rejoin_point` (377), `skipped` (378), `path`
  (379-381) and `rejoin_by` (382). Processed files are rebuilt on every
  run. Fix: drop the compatibility defaults (a model change; check how
  many test helpers rely on them), or fix the docstring.
- [x] **C2 (L) `ingest store` pushes to git**, but ingest is documented as
  "fetch only". Fix: move it out of `ingest/`, or reword the rule.
  (Decision 10: reword. `CLAUDE.md` is reworded, in D7; left:
  `ingest/__init__.py`'s docstring, which mentions only `data/raw/`.)
- [x] **C3 (L) `.gitignore` doesn't list `.claude/settings.local.json`**
  (a global ignore covers it on the author's machine only).

### O: reproducibility and operations

- [ ] **O1 (M) The street cache release is built and uploaded by hand**
  (`operating.md`, "Refreshing the street cache"); the extract dates live
  only in the release description. Fix: a `workflow_dispatch` workflow
  that runs `ingest osm` and `streets`, then
  `gh release upload reference ... --clobber` and updates the description
  (keeping the ODbL notice). It downloads about 540 MB and needs about
  1.2 GB of RAM, which fits a hosted runner.
- [x] **O2 (M, decision 7) Snapshots are stored on a branch of this
  repo**, about 130 KB each, every time they change. `git clone` fetches
  every branch, so clone size keeps growing. Options: a separate data
  repo; release assets; or at least a `git clone --single-branch` note in
  the README.
- [x] **O3 (M, decision 9) The Worker is deployed by pasting it into the
  Cloudflare dashboard**, its URL and repo are hardcoded
  (`cloudflare/trigger/worker.js`, `DISPATCH_URL`), and nothing checks
  that the deployed copy matches the file. Fix: `wrangler.toml` plus
  `wrangler deploy`, with the repo name as a variable; or keep the paste
  and say so plainly. (Done: kept, and `operating.md` says so.)
- [x] **O4 (L) Every default path is relative to the current directory**
  ("run from the repo root"). Fix with R1: resolve paths from the project
  root, or keep the rule and state it once in the README. (Decision 11:
  keep the rule. `paths.py` says it; left: the README, in D1.)

### T: tooling

- [x] **T1 (M, decision 9) ty isn't in the dev dependencies or CI** and
  reports 52 diagnostics: 6 in `src/septa_detours/streets/load.py`
  (osmium submodule imports and a union attribute), the rest in tests
  (`test_model.py` 18, `test_write.py` 13, `test_geojson.py` 9, ...).
  Fix: add it to the dev group with a `[tool.ty]` config, fix the `src/`
  ones, and add a CI step (non-blocking at first). Or stop mentioning it.
  Then document how to run it (`uv run ty check`), and that the VS Code
  extension needs `.venv/bin/python` as the interpreter (dropped from
  `CLAUDE.md` in D7), and update `CLAUDE.md`'s "Stack" line. (Done:
  `ty==0.0.115`, no `[tool.ty]` section needed; `src/` has no
  diagnostics; CI step non-blocking.)
- [x] **T2 (M) A single CLI entry point** (`[project.scripts]`:
  `septa-detours ingest|gtfs|streets|match|export`) would shorten the
  README, the workflow and the docstrings. Do it before D1/D2 if
  possible, so the commands are documented once, in their final form.
- [x] **T3 (M) Tests sit in one flat folder of 44 files with inconsistent
  names.** `test_site.py` (`export/site.py`) sits beside
  `test_export_site.py` (`export/__main__.py`'s `export_site`);
  `test_notice.py` (parse) beside `test_match_notice.py`; `test_routes.py`
  (gtfs) beside `test_match_routes.py`. Fix: mirror `src/`
  (`tests/{ingest,gtfs,streets,parse,match,export}/test_<module>.py`).
  Watch for: `tests/` has no `__init__.py`, so files with the same name in
  different folders clash unless pyproject sets
  `addopts = "--import-mode=importlib"`. Also update the fixture paths in
  `conftest.py` and CI's commands. (Done: `test_<module>_<part>.py` where
  a module's tests were already split; CI needed no change.)
- [x] **T4 (L) `tests/conftest.py` copies the GTFS schemas** ("must match
  what load_routes returns"). Fix: `gtfs/load.py` exposes one
  `{column: dtype}` schema per table, and conftest imports it. (Done: nine
  copies in five files; `load_routes`, `load_trips` and `load_shapes` had
  no test of their own, so they got one first.)
- [x] **T5 (L) Third-party actions are pinned to major tags**, in a
  workflow with `contents: write`. Fix: pin to commit SHAs (Dependabot
  keeps them updated).

## Suggested order

Steps 1-7 are done, and O3 of step 8 (see "Where things stand").

1. Ask the decisions (done; see "Decisions").
2. **Rules first:** D6 (`backlog.md` becomes the home for status and
   next steps, including the open items in `CLAUDE.md`'s "Next" and in
   the plans), then D7 (rewrite `CLAUDE.md`), so later sessions follow
   the new rules and nothing is lost when "Next" goes.
3. **Structure:** T2 (CLI), R1 then R2 + R10 (`paths.py`), R4 (remove
   `export route`) + R3, then the small R items.
4. **Docs:** D1, D2, D3 + D4 (`architecture.md`), D5, D8, D9.
5. **Verbosity:** V2, then V1 + D5 one package at a time, then V3 and V4.
6. **Geometry:** R5 + R6, R7.
7. **Tests and tooling:** T3, T4, T1, T5.
8. **Ops:** O1, O3, O2, C1-C3 as decided.
9. **Last:** R8 (split `main.js`).

## Finding things

```sh
# History and plan jargon in code ("M1 Bus" is a route name, not a plan step)
grep -rnE '\btier [ABC]\b|\b(W[1-6]|U[1-8]|M[1-9]|P[1-6]|D[1-9])\b|20[0-9]{2}-[0-9]{2}-[0-9]{2}|decided|my call|the user' \
  src web/js web/css web/index.html | grep -v 'M1 Bus'

# Duplicated constants
grep -rnE 'Path\("(data|web)' src
grep -rn '_SNAPSHOT_NAME\|_SNAPSHOT_FORMAT\|_DETOURS_NAME\|_SAFE_ROUTE_ID' src
grep -rn 'noqa' src
grep -rnE '6_?371_?008|1609\.344' src web/js

# Struck-through (done) items left in docs
grep -rn '~~' docs
```

## Done log

(Add `ID: commit subject` as items land; `git log --grep` finds it.)

- D6: docs: rewrite the backlog as the one list of open work
- D7: docs: rewrite CLAUDE.md as working rules and reference
- T2: cli: one septa-detours command for every package
- R1: paths: one home for every default path
- R2, R10: paths: one definition of each file name, and newest()
- R4, R12: export: remove the export route debugging command
- R3: export: one rule for route keys, route files follow it
- R9, R13: export: one unknown-route check; skipped_collection needs shapes
- R11: io: write_bytes_atomic is write_chunks_atomic with one chunk
- R14: ingest: make_client moves to ingest/client.py
- D1, D2, O2, O4: docs: one command reference, docs/development.md
- D4 (D3 part 1): docs: architecture.md, how it works and why
- D3 part 2: docs: reasons beside the export constants, not in the plans
- D3 part 3: docs: delete the finished plans and the notes
- D8, D9: docs: README layout, CLAUDE.md without it, Worker not deployed
- V2: lint: the commands may print; no noqa for it
- V1 + D5, parse/: parse: docstrings say what, not how they came to be
- V1 + D5, match/: match: docstrings without tiers, dates or counts
- V1 + D5, export/: export: no schema changelog or plan IDs in docstrings
- V1 + D5, ingest/, C2: ingest: says it stores snapshots too
- V1 + D5, gtfs/ + streets/: gtfs, streets: docstrings say what's true now
- V1 + D5 + C1, model.py: model: defaults explained, read_detours honest
- V1 + R6, shared modules: geo: say where the real projection is used
- D2 (left over in `data.js`): web: data errors name the septa-detours
  command
- V1 + D5, `web/js/` pure modules: web: pure modules' docstrings without
  plan IDs or history
- V1 + D5, `web/js/` DOM modules: web: sidebar, mapview and main without
  plan IDs or tutorials
- V1 + D5, `web/css/`, `index.html`: web: app.css and index.html without
  plan IDs or dates
- V3: model: one bounded type for lon, lat and lines
- V3: model: StartPoint becomes RoutePoint
- V3: geo: LonLat and Line name the coordinate arguments
- C3: repo: ignore .claude/settings.local.json in the repo itself
- R5: geo: one local projection, shared by distances and simplify
- R5: export: distinct_pieces and cut_along use the shared projection
  (output changed, accepted: route pieces split slightly differently,
  bus 96's skipped stretch now right by luck; backlog: cut around a loop)
- R7: web: one geo.js for the page's distances, as geo.py
- T3: tests: mirror src/, one folder per package
- T4: tests: pin load_routes, load_trips and load_shapes
- T4: gtfs: one schema per table; tests import it instead of copying it
- T1: streets: import osmium's submodules; say the filter yields ways
- T1: deps: ty in the dev group, pinned, and in CI (not blocking yet)
- T5: ci: pin every action to a commit
- O3: docs: operating, the Worker is pasted into the dashboard
