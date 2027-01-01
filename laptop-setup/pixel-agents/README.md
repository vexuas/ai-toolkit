# Pixel office in cmux

With a few sessions and their subagents running, I want to see who is who, and who is waiting on me, without clicking around. So this is [Pixel Agents](https://github.com/pixel-agents-hq/pixel-agents), where every agent is a little pixel character in an office, docked next to my terminals in cmux.

I run it from [my fork](https://github.com/vexuas/pixel-agents), which adds four things:

- Each character is named after its session title.
- Subagents keep their task name over their head.
- Subagents sit at a free computer in their session's room, spread out so the names don't cover each other.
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

If the link ever gets out, stop the office and start it with a new token. The old link stops working, so open the new one it prints:

```bash
laptop-setup/pixel-agents/start.sh --rotate-token
```

The office stops when we close that terminal. Only one can run at a time, so the script tells us if there's one up already.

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

I usually have a few sessions going at once, so `office-layout.json` gives each one its own room: five rooms and a lounge. In the office: Edit office layout → the three dots menu → Import Layout, and pick the file.

How it fills up:

- A new session takes the desk at the top of a free room.
- Which room a session gets is random.
- Its subagents take the six computers below it. If there are more than six, the rest stand.
- From the sixth session on, they sit in the lounge. There are no computers there, so their subagents stand.
- If we edit the layout, keep the subagent chairs in the "Team seats" area and the top desk out of it. That's what stops two sessions from sharing a room.

All six rooms fit at normal zoom when the dock is about 800 wide and 1,000 tall. Anything smaller, we zoom out.

## Update it

The steps are in [the fork's README](https://github.com/vexuas/pixel-agents#update-it), both for the original's updates and for getting our own changes onto another laptop. Stop the office and start it again after.

## What it doesn't do

- Codex sessions don't show up, the office only knows Claude Code.
- The cmux sync only covers sessions that `cmux agent list` ties to a Claude session ID.
- A team lead with in-process teammates doesn't get its "..." bubble from cmux, and a teammate's bubble isn't cleared by it. The office's own hooks still handle those.

## Remove it

1. While the office is running, turn off Settings → Claude Code → Instant Detection (Hooks). Turn off Usage Bars there too if it's on, otherwise Claude's status line keeps pointing at a folder we're about to delete.
2. Stop the server with Ctrl+C.
3. Delete `~/.pixel-agents`, and the fork's folder if we don't want it.

Keep `needs-you.sh`, that one is ours and has nothing to do with the office.
