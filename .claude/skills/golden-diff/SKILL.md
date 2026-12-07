---
name: golden-diff
description: Show that a refactor leaves the real pipeline's output byte-identical, or which real detours a behaviour change touches, with tools/golden.sh before and after. Use for any refactor of src/, and for a behaviour change whose effect on real data should be shown.
---

# Golden diff

`tools/golden.sh <out_dir>` runs the real pipeline on every snapshot in
`data/raw/alerts/` from a copy of a working tree (about 2 min, with the
real data in `data/`; usage in its header). A refactor passes the
existing tests unchanged and leaves this output identical.

1. **Baseline from HEAD**, while the working tree holds the change.
   golden.sh copies the tree it runs from, so build a tree at HEAD:

   ```sh
   git worktree add "$TMPDIR/base" HEAD
   cp -r tools "$TMPDIR/base/"          # tools/ is gitignored
   ln -s "$PWD/data" "$TMPDIR/base/data" # golden links its inputs from data/
   ```

   `git worktree add` and `remove` fail inside Claude's Bash sandbox
   (`.git/worktrees` is read-only there): run those two outside it.
2. **Run before and after in one background job**, one after the other,
   never alongside another heavy job, and report when it ends:

   ```sh
   (cd "$TMPDIR/base" && bash tools/golden.sh "$TMPDIR/before") && bash tools/golden.sh "$TMPDIR/after"
   ```

3. **Compare**: `diff -r "$TMPDIR/before/match" "$TMPDIR/after/match"`,
   then `site/` and `deploy/`. For a refactor, any difference is a
   finding: show it and ask before keeping it. For a behaviour change,
   name the detours that changed and why.
4. **Clean up**: `git worktree remove --force "$TMPDIR/base"` deletes the
   `data` symlink, not the real `data/`.

Golden covers only the snapshots in `data/raw/alerts/`. A hosted
snapshot lives on the `snapshots` branch: copy it in first with
`git show origin/snapshots:alerts/<stamp>.json > data/raw/alerts/<stamp>.json`.
