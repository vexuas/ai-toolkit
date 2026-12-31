# My cmux setup

This is how I get my cmux looking the same on every laptop. One script does pretty much everything.

## Setup

1. Install [cmux NEXT DEV](https://cmux.com/next/docs) and open it. You need a Mac with Apple silicon and macOS 14 or later.
2. Run `./apply.sh` from this folder.
3. In Claude Code, run `/theme` and pick "Autumn leaves".

It backs up your old config first (in `~/.config/cmux/look-backups/`), so don't worry about breaking anything. You can run it again any time.

cmux somewhere other than `~/Applications`? Run `CMUX_APP="/path/to/cmux NEXT DEV.app" ./apply.sh`.

## Tweaking it

- **Opacity and colours:** the list at the top of `apply.sh`. Opacity is a bit backwards here: higher means you see less of the picture.
- **Text glow:** `STRENGTH` and `RADIUS` in `text-glow.glsl`.
- **Claude Code colours:** `claude-theme.json`.

Regular cmux and Ghostty read `~/.config/ghostty/config` too, so they get the text glow as well.

## About the picture

Art is by `@in_ayauchi` (going by the signature). I darkened the bright parts of the picture because I couldn't read my text over them. If you have the original, this makes the same version:

```bash
uv run --no-project --with pillow --with numpy --with scipy python tone-picture.py original.png autumn-leaves.jpg
```
