#!/usr/bin/env bash
# Adds the Claude Code hook that names a new session after its first message.
# Pass your ticket prefixes to save them, like ./apply.sh DEMO SHOP
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
claude_settings="$HOME/.claude/settings.json"
install_folder="$HOME/.claude/session-names"
installed_script="$install_folder/name-session.py"
prefixes="$install_folder/ticket-prefixes.txt"
backup="$install_folder/backups/$(date +%Y%m%d-%H%M%S)-$$"

fail() {
  echo "$1" >&2
  exit 1
}

back_up() {
  [[ -f "$1" ]] || return 0
  mkdir -p "$backup"
  cp "$1" "$backup/$2"
}

show_backup() {
  if [[ -d "$backup" ]]; then echo "Your old files are in $backup"; fi
}

# Prints the Claude settings with the naming hook in them, once.
with_naming_hook() {
  /usr/bin/python3 - "$claude_settings" <<'PYTHON'
import json, os, sys

path = sys.argv[1]
# Python exits 2 when the script is missing, which would block every message.
command = '/usr/bin/python3 "$HOME/.claude/session-names/name-session.py" || true'
settings = {}
if os.path.exists(path):
    with open(path) as file:
        settings = json.load(file)
groups = settings.setdefault("hooks", {}).setdefault("UserPromptSubmit", [])
if not any(hook.get("command") == command for group in groups for hook in group.get("hooks", [])):
    groups.append({"hooks": [{"type": "command", "command": command, "timeout": 10}]})
print(json.dumps(settings, indent=2, ensure_ascii=False))
PYTHON
}

new_claude_settings="$(with_naming_hook)" || fail "Couldn't read $claude_settings. Nothing was changed."

back_up "$claude_settings" claude-settings.json
back_up "$installed_script" name-session.py
if (($#)); then back_up "$prefixes" ticket-prefixes.txt; fi

mkdir -p "$install_folder"
cp "$here/name-session.py" "$installed_script"
if (($#)); then printf '%s\n' "$@" > "$prefixes"; fi
printf '%s\n' "$new_claude_settings" > "$claude_settings"

echo "Done. New Claude Code sessions get a name after your first message."
if [[ ! -s "$prefixes" ]]; then echo "No ticket prefixes yet, so only Linear links count as tickets. Add yours with ./apply.sh DEMO SHOP"; fi
show_backup
