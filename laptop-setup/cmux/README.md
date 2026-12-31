# cmux look

My cmux NEXT DEV setup: an autumn leaves background on a black Tomorrow Night theme, with a maroon sidebar, a soft dark glow behind terminal text and matching Claude Code colours.

## Set it up

1. Install [cmux NEXT DEV](https://cmux.com/next/docs) and open it. You need a Mac with Apple silicon and macOS 14 or later.
2. Run `./apply.sh` from this folder.
3. In Claude Code, run `/theme` and pick "Autumn leaves".

The script backs up the files it changes to `~/.config/cmux/look-backups/`. You can run it again any time.

cmux somewhere other than `~/Applications`? Run `CMUX_APP="/path/to/cmux NEXT DEV.app" ./apply.sh`.

## Change it

- **Opacity and colours:** the list at the top of `apply.sh`. A higher opacity means a dimmer picture.
- **Text glow:** `STRENGTH` and `RADIUS` in `text-glow.glsl`.
- **Claude Code colours:** `claude-theme.json`.

Regular cmux and Ghostty read `~/.config/ghostty/config` too, so they get the text glow as well.

## The picture

The art is by `@in_ayauchi`, going by the signature. `autumn-leaves.jpg` is a copy with the pale areas darkened so text stays readable. To rebuild it from the original:

```bash
uv run --no-project --with pillow --with numpy --with scipy python tone-picture.py original.png autumn-leaves.jpg
```
