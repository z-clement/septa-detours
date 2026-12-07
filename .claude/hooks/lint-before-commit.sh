#!/usr/bin/env bash
# PreToolUse hook (Bash, `git commit`): block the commit if ruff's lint or
# format check fails. Only the fast checks: the full list
# (tools/check.sh) runs before every commit anyway. Exit 2 blocks the
# call and shows stderr to Claude.
cmd=$(python3 -c 'import json, sys; print(json.load(sys.stdin).get("tool_input", {}).get("command", ""))')
# The `if` filter is best-effort; check the command is a commit.
grep -qE '(^|[[:space:];&|(/])git([[:space:]]+-[^[:space:]]+([[:space:]]+[^-[:space:]][^[:space:]]*)?)*[[:space:]]+commit([[:space:]]|$)' <<<"$cmd" || exit 0

cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/../..}" || exit 0
unset VIRTUAL_ENV
# .claude/ holds no Python; under Claude's Bash sandbox it can also hold
# unreadable mount points.
if ! out=$(uv run ruff check --extend-exclude .claude . 2>&1 && uv run ruff format --check --extend-exclude .claude . 2>&1); then
  printf 'Blocked by .claude/hooks/lint-before-commit.sh: ruff fails; fix it, then commit.\n%s\n' "$(tail -30 <<<"$out")" >&2
  exit 2
fi
exit 0
