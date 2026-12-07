---
name: mutation-check
description: Prove new or changed logic is tested by breaking it and watching a test fail, with tools/mutate.py. Use after writing or changing logic in src/ or web/js/, before committing it, or when the user asks for a mutation check.
argument-hint: "[file to mutate]"
---

# Mutation check

Write only the pairs; `tools/mutate.py` is the runner (its header has
the full usage). Don't write a new runner.

1. Pick mutants that a careless edit could make: flip a comparison
   (`<` to `<=`), swap arguments, drop a branch, change a constant, return
   early. Cover each new rule the change adds.
2. Write the pairs with the Write tool to `$TMPDIR/pairs.json`, a list of
   `[old, new]`. Each `old` must occur in the target exactly once:
   docstrings and comments often repeat code text, so add context until
   it is unique (the runner reports such a pair as `BAD` and runs none).
3. Run it on the target with the narrowest tests that should catch it:

   ```sh
   python3 tools/mutate.py src/septa_detours/<pkg>/<mod>.py "$TMPDIR/pairs.json" tests/<pkg>/test_<mod>.py
   python3 tools/mutate.py web/js/<mod>.js "$TMPDIR/pairs.json"
   ```

   Python targets run `uv run pytest` with any pytest arguments given; JS
   targets run `node --test web/test/*.test.js`. `-- <command>` runs a
   different test command (it asks for approval).
4. Read every `SURVIVED` line before calling it equivalent. A survivor
   that changes behaviour is a missing test: add one, from a fixture
   where possible, and rerun. Report which survivors are equivalent and
   why.

The runner already does what makes a run trustworthy: a fresh
`PYTHONPYCACHEPREFIX` and `PYTHONDONTWRITEBYTECODE=1` per mutant (a
stale `.pyc` is trusted by mtime and size, so a same-size mutant can run
the previous mutant's bytecode), a clean run before the first mutant,
and restoring the file in `finally`. Check `git status` afterwards
anyway.
