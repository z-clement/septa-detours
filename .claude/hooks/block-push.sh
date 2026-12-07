#!/usr/bin/env bash
# PreToolUse hook (Bash): block any command that runs `git push`, also
# through `bash -c`, a path to git, or global options such as `-C <dir>`.
# Pushing is the user's step. Reads the hook's JSON on stdin; exit 2
# blocks the call and shows stderr to Claude, exit 0 leaves the normal
# permission flow.
cmd=$(python3 -c 'import json, sys; print(json.load(sys.stdin).get("tool_input", {}).get("command", ""))')
# git (after a start, a separator, a quote or a /), any global options,
# then the push subcommand. `git stash push` and a commit message that
# mentions push don't match: their word after git isn't an option.
boundary='(^|[[:space:];&|(`"'\''/])'
options='([[:space:]]+-[^[:space:]]+([[:space:]]+[^-[:space:]][^[:space:]]*)?)*'
end='([[:space:];&|)`"'\'']|$)'
if grep -qE "${boundary}git${options}[[:space:]]+push${end}" <<<"$cmd"; then
  echo "Blocked by .claude/hooks/block-push.sh: Claude never pushes in this repo. Commit, then ask the user to push." >&2
  exit 2
fi
exit 0
