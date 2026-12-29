# ai-toolkit

The **repo** is `ai-toolkit`, the main copy of my Claude setup.
The **marketplace** is `vexuas-plugins`, the catalog that tells Claude Code what it can install from here.
The **plugin** is `personal-workflows`, the skills and agents you actually install.

What's in the top folders:

- `.claude-plugin/`: the marketplace catalog
- `.github/`: runs the checks on GitHub
- `laptop-setup/`: my global Claude Code instructions and settings
- `plugins/`: the plugin itself
- `reference/`: old scheduled task prompts
- `scripts/`: build and check scripts

## Install

```bash
claude plugin marketplace add vexuas/ai-toolkit
claude plugin install personal-workflows@vexuas-plugins
```

The repo is public, so installing needs no GitHub sign-in. What's in the plugin and what it needs is in [its own README](plugins/personal-workflows/README.md).

## Laptop setup

- Copy `laptop-setup/CLAUDE.md` to `~/.claude/CLAUDE.md` if there isn't one yet.
- Got a `~/.claude/settings.json` already? Merge `laptop-setup/settings.json` into it by hand, never overwrite it.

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
