# My cmux setup

This is how I get my cmux looking the same on every laptop. One script does pretty much everything.

## Setup

1. Install [cmux NEXT DEV](https://cmux.com/next/docs) and open it. You need a Mac with Apple silicon and macOS 14 or later.
2. Run `./apply.sh` from this folder.
3. In Claude Code, run `/theme` and pick "Autumn leaves".

It backs up your old config first (in `~/.config/cmux/look-backups/`), so don't worry about breaking anything. You can run it again any time.

cmux somewhere other than `~/Applications`? Run `CMUX_APP="/path/to/cmux NEXT DEV.app" ./apply.sh`.

## Undoing it

Each run gets its own backup folder, and the script prints which one. Copy these back from the first run's folder:

| Backup | Goes to |
|---|---|
| `cmux-next.json` | the `file` path that `cmux settings validate` prints |
| `ghostty-config` | `~/.config/ghostty/config` |
| `text-glow.glsl` | `~/.config/ghostty/text-glow.glsl` |
| `claude-theme.json` | `~/.claude/themes/autumn-leaves.json` |

Then run `cmux settings reload-configuration` in a cmux terminal, and pick your old theme in Claude Code with `/theme`.

It only backs up files you already had, so on a new laptop the first run might not make a folder at all. For anything missing:

- **`cmux-next.json`:** run `cmux settings reset <name>` for each setting in the list at the top of `apply.sh`.
- **`ghostty-config`:** delete the block between the `ai-toolkit cmux look` lines in `~/.config/ghostty/config`.

## Tweaking it

- **Opacity and colours:** the list at the top of `apply.sh`. Opacity is a bit backwards here: higher means you see less of the picture.
- **New tabs:** the script also makes ⌘N open a terminal instead of the New Tab page, since that's what I like. Take out the `tabs.newTabTemplate` line in `apply.sh` if you don't want that.
- **Text glow:** `STRENGTH` and `RADIUS` in `text-glow.glsl`.
- **Claude Code colours:** `claude-theme.json`.

Regular cmux and Ghostty read `~/.config/ghostty/config` too, so they get the text glow as well.

## About the picture

Art is by `@in_ayauchi` (going by the signature). I darkened the bright parts of the picture because I couldn't read my text over them. If you have the original, this makes the same version:

```bash
uv run --no-project --with pillow --with numpy --with scipy python tone-picture.py original.png autumn-leaves.jpg
```
