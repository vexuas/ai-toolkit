# Pixel office in cmux

With a few sessions and their subagents running, I want to see who is who, and who is waiting on me, without clicking around. So this is [Pixel Agents](https://github.com/pixel-agents-hq/pixel-agents), where every agent is a little pixel character in an office, docked next to my terminals in cmux.

I run it from [my fork](https://github.com/vexuas/pixel-agents), which adds three things:

- Each character is named after its session title.
- Subagents keep their task name over their head.
- With `--cmux`, waiting and finished follow what cmux says, so the "..." bubble goes once I've answered.

The office code all lives in the fork. This folder is only the setup.

## What we need

- cmux, set up as in [my cmux setup](../cmux/README.md).
- Node 22 or later, on the `PATH`. The office's hooks run plain `node`, so if we only just set Node up, we need to replace any terminal that was opened before that.

## Clone and build

```bash
git clone https://github.com/vexuas/pixel-agents.git ~/Projects/pixel-agents
cd ~/Projects/pixel-agents
git switch feat/cmux-office   # skip this once it's merged into main
git remote add upstream https://github.com/pixel-agents-hq/pixel-agents.git
git remote set-url --push upstream no-pushing-to-upstream
npm install
npm run build
```

## Start it

From a terminal inside cmux, at the top of this repo:

```bash
laptop-setup/pixel-agents/start.sh
```

Cloned the fork somewhere else? Put `PIXEL_AGENTS_DIR=/path/to/it` in front.

It prints a link. **That link has an access token in it**, so don't share it, screenshot it or commit it. Without the token the page is view only. The token stays the same between starts.

The office stops when we close that terminal.

## Dock it

Open the link in a cmux browser tab. There are two ways to keep it on screen, so pick whichever is nicer:

- Give the tab its own workspace, then run "Dock Left/Right/Top/Bottom" on that workspace.
- Or put the tab in cmux's built-in Dock (⌥⌘B). Don't put the link in `dock.json`, it has the token.

## Set up the office

These are saved in `~/.pixel-agents/`, so it's once per machine.

1. The first time, the office asks to add its hooks to `~/.claude/settings.json`. Back that file up, then say yes (the first-run tour calls it "Live updates"). The switch is under Settings → Claude Code → Instant Detection (Hooks) if we need it later.
2. Settings → General → turn on Watch All Sessions, otherwise sessions in other folders don't show up.
3. Settings → Agents → Labels:
   - Under "Show agent labels when:", turn on all four. They start off, and names only show on hover until then.
   - Under Resting Parts, untick Directory, Branch and Activity so the name has room.

## Import the layout

`office-layout.json` isn't in this folder yet, I still need to draw the bigger office. Once it's here: Layout → the three dots menu → Import Layout, and pick the file.

## Pull upstream updates

```bash
cd ~/Projects/pixel-agents
git fetch upstream
git merge upstream/main
npm install
npm run build
```

Then restart the office.

## What it doesn't do

- Codex sessions don't show up, the office only knows Claude Code.
- The cmux sync only covers sessions that `cmux agent list` ties to a Claude session ID.
- A team lead with in-process teammates doesn't get its "..." bubble from cmux, and a teammate's bubble isn't cleared by it. The office's own hooks still handle those.

## Remove it

1. While the office is running, turn off Settings → Claude Code → Instant Detection (Hooks). Turn off Usage Bars there too if it's on, otherwise Claude's status line keeps pointing at a folder we're about to delete.
2. Stop the server with Ctrl+C.
3. Delete `~/.pixel-agents`, and the fork's folder if we don't want it.

Keep `needs-you.sh`, that one is ours and has nothing to do with the office.
