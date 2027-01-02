# ai-toolkit

This is my AI dev workflow setup: the skills and agents I use, my laptop config and some old scheduled task prompts. I'm primarily using Claude at the moment, so everything here is built for that.

The skills and agents come as a plugin called `personal-workflows`, so you can install them in Claude Code straight from this repo.

What's in the top folders:

- `.claude-plugin/`: the marketplace catalog
- `.github/`: runs the checks on GitHub
- `laptop-setup/`: my global Claude Code instructions and settings, my cmux look and the pixel office
- `plugins/`: the plugin itself
- `reference/`: old scheduled task prompts
- `scripts/`: build and check scripts
- `tests/`: tests for the plugin's scripts

## Install

```bash
claude plugin marketplace add vexuas/ai-toolkit
claude plugin install personal-workflows@vexuas-plugins
```

The first command adds this repo to Claude Code as a marketplace called `vexuas-plugins`. The second installs the plugin from it.

The repo is public, so installing needs no GitHub sign-in. What's in the plugin and what it needs is in [its own README](plugins/personal-workflows/README.md).

## My cmux setup

I wanted my terminal to look nice. This is cmux NEXT DEV before and after I messed around with it:

| Before | After |
|---|---|
| ![Default cmux with a plain dark grey window](laptop-setup/cmux/before.jpg) | ![My cmux with the autumn leaves background and maroon sidebar](laptop-setup/cmux/after.jpg) |

If you want the same thing, the steps are [here](laptop-setup/cmux/README.md). Art is by `@in_ayauchi`, go check them out.

There's also a little pixel office that sits next to my terminals and shows what all my agents are up to. Each session gets its own room:

![My cmux with the pixel office docked on the right, showing five rooms and a lounge](laptop-setup/pixel-agents/docked.jpg)

The steps for that are [here](laptop-setup/pixel-agents/README.md).

## Laptop setup

- Copy `laptop-setup/CLAUDE.md` to `~/.claude/CLAUDE.md` if there isn't one yet.
- Got a `~/.claude/settings.json` already? Merge `laptop-setup/settings.json` into it by hand, never overwrite it.
- For the cmux look, follow [its README](laptop-setup/cmux/README.md).
- For the pixel office, follow [its README](laptop-setup/pixel-agents/README.md).

## Update a machine

```bash
claude plugin marketplace update vexuas-plugins
claude plugin update personal-workflows@vexuas-plugins
```

This only updates the plugin. If `laptop-setup/CLAUDE.md` changed, compare it with `~/.claude/CLAUDE.md` and copy the changes over by hand, or the old rules stay.

Then restart Claude Code. Auto-update is off by default, you can turn it on in `/plugin` > Marketplaces.

## Change the plugin

1. Edit it.
2. Bump `version` in `plugins/personal-workflows/.claude-plugin/plugin.json`. Without it, machines keep the old copy.
3. Run `python3 scripts/check.py`.
4. Changed `swarm-composer`, `reviewer` or `planner`? Run their examples too, CI doesn't. These use real tokens.
   - `swarm-composer`: `claude plugin eval ./plugins/personal-workflows --tag swarm-composer --ablation none --model opus --judge-model sonnet --no-publish`
   - `reviewer` and `planner`: `claude plugin eval ./plugins/personal-workflows --tag agents --ablation none --model sonnet --judge-model sonnet --no-publish --scaffold --allow-tools Bash Write Edit`
   - For just one of them, use `--tag reviewer` or `--tag planner`.
   - 1.00 means every check passed. If a score drops after your change, open the report it prints to see which check failed.
   - On a Mac with Apple's `git`, you'll see git errors in the report, since it can't start in the sandbox. Our agents pass without it, so it's probably not why a score dropped.
   - On Linux, install `bubblewrap` and `socat` first, or the `reviewer` and `planner` examples can't run.
5. Push.

## Refresh the claude.ai copy

The claude.ai copy doesn't update from this repo.

1. Run `python3 scripts/build_plugin.py`.
2. Upload `dist/personal-workflows.plugin` in claude.ai to replace the old one.

claude.ai rejects `<` or `>` in a skill or agent description, so keep them out (the check script catches it).

## Reference

The scheduled tasks in `reference/scheduled-tasks/` are old prompts to copy from, not something to run as is.
