# Operating the hosted site

The site, https://phldetours.fyi/, is rebuilt by GitHub Actions every
15 minutes and served by GitHub Pages. How it fits together, and the
data sources' terms: `architecture.md`, "Hosting".

The domain is a repository setting (Settings -> Pages -> Custom
domain), not a file in the site: Actions deployments ignore `CNAME`.
Its DNS, at the registrar, is four A records for the bare domain (and
four AAAA) pointing at GitHub Pages' addresses, plus the TXT record
that verifies the domain on the account. The old
`z-clement.github.io/septa-detours/` address redirects to it.

## What runs

- **`publish`** (`.github/workflows/publish.yml`), every 15 minutes and
  on "Run workflow":
  1. GTFS: restore the newest cache of SEPTA releases, `ingest gtfs` (a
     download only for a release in effect yesterday, today or tomorrow
     that isn't cached; the cache keeps just those), `gtfs unpack` (the
     one in effect today), `gtfs check` (a `::warning::` within 14 days
     of a feed's end). If GitHub's release list can't be read, it warns
     and uses the cached releases.
  2. `streets.parquet` from this repo's `reference` release.
  3. `ingest` -> `match` -> `export site` -> `export deploy _site` ->
     Pages.
  4. `ingest store`: the snapshot onto the `snapshots` branch, only if
     it changed. Allowed to fail (`continue-on-error`), so a git problem
     never keeps riders on old data.

  Any failed step before the deploy stops the run, and the last good
  site stays up. Every download tries a failed connection twice more
  (`ingest/client.py`); a bad status fails at once.
- **The trigger** (`cloudflare/trigger/worker.js`; **not deployed yet**:
  until it is, only GitHub's own schedule runs `publish`): a Cloudflare
  Worker whose Cron Trigger (`*/15 * * * *`) starts `publish` through the
  `workflow_dispatch` API, because GitHub's own schedule drops most runs
  (below). GitHub's schedule stays on as a backup; overlapping runs
  queue (`publish`'s concurrency group). It is deployed by pasting
  `worker.js` into the Cloudflare dashboard (no `wrangler`): the
  dashboard's copy is the one that runs, and nothing checks that it
  still matches the file. The repo it dispatches to is written into
  `worker.js` (`DISPATCH_URL`): a fork changes it there. Setting it up:
  "Routine chores".
- **`streets`** (`.github/workflows/streets.yml`), monthly (the 10th,
  07:23 UTC) and on "Run workflow": rebuilds the street cache from fresh
  OSM extracts and replaces it, with its description, in the `reference`
  release ("Routine chores").
- **`test`** (`.github/workflows/test.yml`), on every push to `main` and
  every pull request: ruff, pytest, `node --test web/test/*.test.js` and
  `cloudflare/trigger/*.test.js`, then ty (not blocking yet).
- **Dependabot** (`.github/dependabot.yml`): one grouped pull request
  for action updates (weekly) and one for Python packages (monthly).
  Merge when `test` is green. Every action is pinned to a commit, with
  its release in a comment; Dependabot's pull requests update both.

## Is it working?

- **The page** shows "N detours as of <time>". Over an hour old, an
  amber banner says so: the job has stopped or is failing.
- **Actions tab**: the `publish` runs. The Worker's show as
  `workflow_dispatch`, GitHub's own as `schedule`. GitHub starts
  scheduled runs late and drops many: on `*/15` it started 3 of ~96 in
  the first day, and on `4,19,34,49` none in the first hour
  (2026-11-28), hence the Worker. Without `gh`, the runs are listed at
  `https://api.github.com/repos/z-clement/septa-detours/actions/workflows/publish.yml/runs`.
- **The Worker**: Cloudflare dashboard -> Workers & Pages -> the worker
  -> Logs / Cron events. A failed dispatch fails the cron event with
  GitHub's answer (e.g. `GitHub answered 401: Bad credentials`).
- **Snapshots**: the `store` step can fail without turning the run red.
  Check the branch still grows:
  `git fetch origin snapshots && git log -1 --format=%cd origin/snapshots`.
- **GTFS end dates**: warnings show as annotations on the run's summary.
  A new SEPTA release is picked up by itself once it's in effect, so
  there is nothing to download by hand: a warning means no newer release
  is in effect yet (SEPTA hasn't published one, it starts later, or its
  tag isn't one `ingest gtfs` recognizes).

## Fixing things

- **Re-run**: Actions -> publish -> "Run workflow" (branch `main`).
- **Schedule switched off**: GitHub disables a public repo's scheduled
  workflows after 60 days without activity in the repo (the job's own
  snapshot pushes may not count). Actions -> publish (and streets) ->
  "Enable workflow". The Worker's dispatches still work while it's off.
- **The Worker's token expired** (401s in its cron events, no
  `workflow_dispatch` runs): make a new token as in "Setting up the
  trigger" step 1, and replace the `GITHUB_TOKEN` secret.
- **A failed step**: every step is a command you can run locally from
  the repo root (`docs/development.md`), against the same inputs.

## Routine chores

- **Setting up the trigger** (once; again to change `worker.js`):
  1. GitHub -> Settings -> Developer settings -> Fine-grained tokens ->
     Generate. Repository access: only `z-clement/septa-detours`.
     Permissions: Actions: Read and write (Metadata: read-only comes
     with it). Pick an expiry and note it here: _not yet created_.
  2. Cloudflare dashboard -> Workers & Pages -> Create -> Worker
     ("Hello World"), named e.g. `septa-detours-trigger`. Edit code:
     replace it with `cloudflare/trigger/worker.js`, Deploy. The
     dashboard is the only copy that runs: paste again after a change.
     Check the deploy took: the code view shows `scheduled`, not
     "Hello World" (a failed deploy keeps the old code, which has no
     `scheduled`, so every cron event fails). In the editor, the
     schedule tab's "Trigger scheduled event" runs it once now.
  3. The worker -> Settings -> Variables and Secrets -> Add, type
     Secret, name `GITHUB_TOKEN`, the token from step 1.
  4. Settings -> Trigger events -> Add -> Cron Triggers:
     `*/15 * * * *` (UTC).
  5. Check: after the next quarter hour, a `workflow_dispatch` run on
     the Actions tab, and a successful event under the worker's cron
     events.
- **Refreshing the street cache**: the `streets` workflow runs monthly
  on its own; to pick up an OSM change sooner, Actions -> streets ->
  "Run workflow" (branch `main`). It replaces `streets.parquet` in the
  `reference` release and rewrites the release's description (the ODbL
  notice, then the extracts it was built from); the next `publish` run
  uses it. A new cache can change which detours are placed (a renamed
  or redrawn street matches differently), with nobody watching: compare
  `status.json`'s `detours.placed` just before and after it. A run that
  fails or times out while building uploads nothing, and the old cache
  stays. By hand, the same steps:
  `uv run septa-detours ingest osm` and `uv run septa-detours streets`,
  then `gh release upload reference data/processed/streets.parquet
  --clobber`, and the description from
  `streets.cache.release_notes(read_street_cache_info())`.
- **Updating MapLibre**: the page serves its own copy, in
  `web/vendor/maplibre-gl-<version>/`. For a new v5 release, make the
  new version's folder with `dist/maplibre-gl.js`, `dist/maplibre-gl.css`
  and `LICENSE.txt` from `https://unpkg.com/maplibre-gl@<version>/`,
  check them against a second copy of the npm release
  (`https://data.jsdelivr.com/v1/packages/npm/maplibre-gl@<version>?structure=flat`
  lists each file's SHA-256, which is `openssl dgst -sha256 -binary
  <file> | openssl base64 -A`), point the two tags in `web/index.html`
  at it, and delete the old folder. Stay on v5 while the page has no build
  step (v6 is ESM-only; `web/index.html` says more). `mapview.addLocate`
  replaces the `GeolocateControl`'s private `_updateCamera`: if the
  console then says it's gone, the control moves the camera on its own
  again (a route link would jump to the rider's location on load).
- **Changing the data contract**: bump `SCHEMA_VERSION` in both
  `export/contract.py` and `web/js/data.js`. An open page with the old
  code is offered a reload, and an old cached page asks for one.

## Riders' side

An open page checks for newer detours every 5 minutes (and when its tab
is shown again) and offers a Reload button. It never reloads by itself.
Code is published under content-hashed folders (`js-<hash>/`), and data
files under `?v=<generated_at>`, so Pages' 10-minute cache never mixes
two versions.
