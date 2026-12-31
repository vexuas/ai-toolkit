#!/usr/bin/env bash
# Puts "Needs you" on this agent's row in the cmux sidebar until its question is answered.
# Claude Code runs it as a PermissionRequest hook, so it must return right away and print nothing.
[[ -x "${CMUX_TUI_CLI:-}" && -n "${CMUX_TUI_TERMINAL_ID:-}" ]] || exit 0

label="needs-you-$CMUX_TUI_TERMINAL_ID"

is_waiting() {
  local agents tries=0
  # No answer from cmux isn't the same as no open question, so give up without clearing the label.
  until agents="$("$CMUX_TUI_CLI" agent list --terminal "$CMUX_TUI_TERMINAL_ID" --state blocked)"; do
    ((++tries < 30)) || exit
    sleep 2
  done
  grep -q "$CMUX_TUI_TERMINAL_ID" <<< "$agents"
}

follow_question() {
  trap '' HUP
  local workspace tries=0
  until is_waiting; do
    ((++tries < 10)) || return
    sleep 0.5
  done
  # Clearing by ID still works after the terminal has closed, "current" may not.
  tries=0
  until workspace="$("$CMUX_TUI_CLI" workspace current status set "$label" "Needs you" | awk '$1 == "value.workspace_id" {print $2}')" && [[ -n "$workspace" ]]; do
    ((++tries < 30)) || return
    sleep 2
  done
  # Back-to-back questions share one label, so an earlier run may have just cleared it.
  while is_waiting; do
    "$CMUX_TUI_CLI" workspace "$workspace" status set "$label" "Needs you"
    sleep 2
  done
  tries=0
  until "$CMUX_TUI_CLI" workspace "$workspace" status clear "$label"; do
    ((++tries < 30)) || return
    sleep 2
  done
}

follow_question </dev/null >/dev/null 2>&1 &
