#!/usr/bin/env bash
# Applies the autumn leaves look and the "Needs you" label to cmux NEXT DEV, Ghostty and Claude Code.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
app="${CMUX_APP:-$HOME/Applications/cmux NEXT DEV.app}"
cli="$app/Contents/Resources/bin/cmux"

picture="$HOME/.config/cmux/backgrounds/autumn-leaves.jpg"
glow="$HOME/.config/ghostty/text-glow.glsl"
ghostty_config="$HOME/.config/ghostty/config"
claude_theme="$HOME/.claude/themes/autumn-leaves.json"
claude_settings="$HOME/.claude/settings.json"
needs_you="$HOME/.config/cmux/needs-you.sh"
backup="$HOME/.config/cmux/look-backups/$(date +%Y%m%d-%H%M%S)-$$"

block_start="# ai-toolkit cmux look start"
block_end="# ai-toolkit cmux look end"

# An area can be dimmer than the window but never clearer, so backgroundOpacity is the lowest.
settings=(
  appearance.theme "light:Tomorrow Night,dark:Tomorrow Night"
  appearance.themeEdits '{"Tomorrow Night/background":"#000000"}'
  appearance.accent red
  appearance.background "file:$picture"
  appearance.backgroundOpacity 0.4
  appearance.surfaces.terminal.opacity 0.4
  appearance.surfaces.tabBar.opacity 0.7
  appearance.surfaces.tabBar.color "#1a080b"
  appearance.surfaces.sidebar.opacity 0.8
  appearance.surfaces.sidebar.color "#2a0d11"
  tabs.newTabTemplate terminal
  sidebar.workspaceRow.agentStatus true
)

# These variables point at whichever cmux this terminal runs in, which may be another build.
run_cmux() {
  env -u CMUX_SOCKET_PATH -u CMUX_BUNDLE_ID -u CMUX_TAG "$cli" "$@"
}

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

set_setting() {
  run_cmux settings set "$1" "$2" >/dev/null || fail "cmux did not accept $1. $(show_backup)"
}

# Prints the Claude settings with the "Needs you" hook in them, once.
with_needs_you_hook() {
  /usr/bin/python3 - "$claude_settings" <<'PYTHON'
import json, os, sys

path = sys.argv[1]
command = '"$HOME/.config/cmux/needs-you.sh"'
settings = {}
if os.path.exists(path):
    with open(path) as file:
        settings = json.load(file)
groups = settings.setdefault("hooks", {}).setdefault("PermissionRequest", [])
if not any(hook.get("command") == command for group in groups for hook in group.get("hooks", [])):
    groups.append({"hooks": [{"type": "command", "command": command}]})
print(json.dumps(settings, indent=2, ensure_ascii=False))
PYTHON
}

[[ -x "$cli" ]] || fail "cmux NEXT DEV is not at $app. Install it first, or set CMUX_APP to where it is."
run_cmux settings explain appearance.background >/dev/null 2>&1 || fail "Open cmux NEXT DEV first, then run this again."

# cmux saves a setting name it does not know without an error.
known="$(run_cmux settings list --keys)"
for ((i = 0; i < ${#settings[@]}; i += 2)); do
  grep -qxF "${settings[i]}" <<< "$known" || fail "This version of cmux has no setting called ${settings[i]}. Nothing was changed."
done

if [[ -f "$ghostty_config" ]]; then
  awk -v s="$block_start" -v e="$block_end" '
    $0 == s {if (open) bad = 1; open = 1}
    $0 == e {if (!open) bad = 1; open = 0}
    END {exit bad || open}
  ' "$ghostty_config" || fail "The ai-toolkit markers in $ghostty_config don't pair up. Fix that by hand first."
fi

new_claude_settings="$(with_needs_you_hook)" || fail "Couldn't read $claude_settings. Nothing was changed."

cmux_settings="$(run_cmux settings validate | sed -n 's/^file  *//p')"
back_up "$cmux_settings" cmux-next.json
back_up "$ghostty_config" ghostty-config
back_up "$glow" text-glow.glsl
back_up "$claude_theme" claude-theme.json
back_up "$claude_settings" claude-settings.json
back_up "$needs_you" needs-you.sh

mkdir -p "$(dirname "$picture")" "$(dirname "$glow")" "$(dirname "$claude_theme")"
cp "$here/autumn-leaves.jpg" "$picture"
cp "$here/text-glow.glsl" "$glow"
cp "$here/claude-theme.json" "$claude_theme"
cp "$here/needs-you.sh" "$needs_you"
chmod +x "$needs_you"
printf '%s\n' "$new_claude_settings" > "$claude_settings"

kept=""
if [[ -f "$ghostty_config" ]]; then
  kept="$(awk -v s="$block_start" -v e="$block_end" '$0 == s {skip = 1} !skip {print} $0 == e {skip = 0}' "$ghostty_config")"
fi
{
  if [[ -n "$kept" ]]; then printf '%s\n' "$kept"; fi
  cat <<CONFIG
$block_start
custom-shader = $glow
custom-shader-animation = false
font-thicken = true
$block_end
CONFIG
} > "$ghostty_config"

for ((i = 0; i < ${#settings[@]}; i += 2)); do
  set_setting "${settings[i]}" "${settings[i + 1]}"
done
run_cmux settings reload-configuration >/dev/null 2>&1 || echo "Restart cmux NEXT DEV to see the text glow."

echo "Done. In Claude Code, run /theme and pick \"Autumn leaves\"."
show_backup
