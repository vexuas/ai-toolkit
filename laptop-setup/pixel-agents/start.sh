#!/usr/bin/env bash
# Starts the pixel office from our fork, kept in step with cmux. Run it from a cmux terminal.
set -euo pipefail

dir="${PIXEL_AGENTS_DIR:-$HOME/Projects/pixel-agents}"
cli="$dir/dist/cli.js"
port=4777

fail() {
  echo "$1" >&2
  exit 1
}

command -v node >/dev/null || fail "Couldn't find node on your PATH. Install Node 22 or later, then open a new terminal."
version="$(node --version)"
major="${version#v}"
((${major%%.*} >= 22)) || fail "The office needs Node 22 or later, this terminal has $version."

[[ -f "$cli" && -f "$dir/dist/webview/index.html" ]] ||
  fail "There's no built office in $dir. Run npm install and npm run build there, or set PIXEL_AGENTS_DIR to where the fork is."
# A build without the flag ignores it, and the statuses would quietly drift apart.
grep -qF -- "--cmux" "$cli" || fail "The office in $dir was built without --cmux. Check it's on the branch the README says, then run npm run build."

[[ -x "${CMUX_TUI_CLI:-}" ]] || fail "This isn't a cmux terminal (CMUX_TUI_CLI isn't set). Run this from a terminal inside cmux."

# The office would quietly reuse the one already running, old build and all.
! lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1 ||
  fail "Something is already using port $port, most likely an office that's still running. Stop that one first (Ctrl+C in its terminal), then start again."

exec node "$cli" --port "$port" --no-terminal --cmux "$@"
