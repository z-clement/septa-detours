---
name: headless-check
description: Check the map page in headless Brave - screenshots, taps, drags, hash links, page state - with tools/headless.sh and the steps.mjs / shot.mjs scripts. Use to verify a change to web/ that node --test can't cover, or to record a steps run before and after refactoring the page's DOM code.
argument-hint: "[page path, e.g. /#route=bus-64]"
---

# Headless check

`tools/headless.sh` serves `web/`, starts headless Brave with a fresh
profile on CDP port 9333, runs one script, then stops both by PID:

```sh
bash tools/headless.sh steps.mjs /#route=bus-64 390 844 "$TMPDIR/steps.json"
bash tools/headless.sh shot.mjs / "$TMPDIR/page"
```

The step list (`wait`, `eval`, `shot`, `touch`, `cdp`, `sh`) is in
`tools/steps.mjs`'s header; below 700 px wide it emulates a phone. Write
`steps.json` with the Write tool. `tools/shots.sh` takes the standard
four screenshots but needs its own server on port 8000 (see its header).

- **Run it outside Claude's Bash sandbox.** Brave can't create its user
  namespaces there and aborts.
- **The page reads `web/data/`.** Run `septa-detours export site` first
  if the data contract or the export changed.
- **A busy port stops the run.** An old headless Brave still holding 9333
  answers in place of the new one and serves cached ES modules ("X is not
  a function" for code that is on disk). Find it with `ss -ltnp` and stop
  it by PID or by its profile path, never by the name `brave`: the
  user's own browser is running.
- **Screenshots cost context.** Prefer `eval` steps that read state; take
  a screenshot only to judge layout, at the size that shows it.

To refactor the page's DOM code: record a `steps.mjs` run (taps, drags,
hash links, Back, banners, reading state with `eval`) before the change,
rerun it to make sure it repeats exactly, then diff its output after
each step.
