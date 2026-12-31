# ai-toolkit

This is my AI dev workflow setup: the skills and agents I use, my laptop config and some old scheduled task prompts. I'm primarily using Claude at the moment, so everything here is built for that.

The skills and agents come as a plugin called `personal-workflows`, so you can install them in Claude Code straight from this repo.

What's in the top folders:

- `.claude-plugin/`: the marketplace catalog
- `.github/`: runs the checks on GitHub
- `laptop-setup/`: my global Claude Code instructions and settings, and my cmux look
- `plugins/`: the plugin itself
- `reference/`: old scheduled task prompts
- `scripts/`: build and check scripts

## Install

```bash
claude plugin marketplace add vexuas/ai-toolkit
claude plugin install personal-workflows@vexuas-plugins
```

The first command adds this repo to Claude Code as a marketplace called `vexuas-plugins`. The second installs the plugin from it.

The repo is public, so installing needs no GitHub sign-in. What's in the plugin and what it needs is in [its own README](plugins/personal-workflows/README.md).

## How my cmux looks

An autumn leaves background on a black theme, with a maroon sidebar, a soft glow behind the text and matching Claude Code colours.

| Before | After |
|---|---|
| ![Default cmux with a plain dark grey window](laptop-setup/cmux/before.jpg) | ![My cmux with the autumn leaves background and maroon sidebar](laptop-setup/cmux/after.jpg) |

Want it too? Follow [the setup steps](laptop-setup/cmux/README.md). The art is by `@in_ayauchi`.

## Laptop setup

- Copy `laptop-setup/CLAUDE.md` to `~/.claude/CLAUDE.md` if there isn't one yet.
- Got a `~/.claude/settings.json` already? Merge `laptop-setup/settings.json` into it by hand, never overwrite it.
- For the cmux look, follow [its README](laptop-setup/cmux/README.md).

## Update a machine

```bash
claude plugin marketplace update vexuas-plugins
claude plugin update personal-workflows@vexuas-plugins
```

Then restart Claude Code. Auto-update is off by default, you can turn it on in `/plugin` > Marketplaces.

## Change the plugin

1. Edit it.
2. Bump `version` in `plugins/personal-workflows/.claude-plugin/plugin.json`. Without it, machines keep the old copy.
3. Run `python3 scripts/check.py`.
4. Push.

## Refresh the claude.ai copy

The claude.ai copy doesn't update from this repo.

1. Run `python3 scripts/build_plugin.py`.
2. Upload `dist/personal-workflows.plugin` in claude.ai to replace the old one.

claude.ai rejects `<` or `>` in a skill or agent description, so keep them out (the check script catches it).

## Reference

The scheduled tasks in `reference/scheduled-tasks/` are old prompts to copy from, not something to run as is.
