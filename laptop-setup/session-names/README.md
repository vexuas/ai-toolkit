# Automatic session names

Claude's own session names can be hard to read, and cmux and the pixel office both show them. They're fine when I mention a ticket, but otherwise I get things like "Python sleep command". This names a new session after its first message, with the ticket and a few words about the task, like "[DEMO-12] Fix login".

## Setup

1. Run `./apply.sh` from this folder with your ticket prefixes, like `./apply.sh DEMO SHOP` for DEMO-12 and SHOP-7.
2. Start a new Claude Code session and send a message.

It adds one `UserPromptSubmit` hook to `~/.claude/settings.json` and copies `name-session.py` to `~/.claude/session-names/`. Your other hooks and settings stay. Old files get backed up first (in `~/.claude/session-names/backups/`), and you can run it again any time. You don't need cmux or the pixel office.

The prefixes go in `~/.claude/session-names/ticket-prefixes.txt`, so they stay on your laptop. Running it without any keeps the ones you have.

Each message it tries to name a session from waits about 2 seconds for the name (5 at most), and each new session uses a little Claude usage.

## How it picks a name

The name is the ticket, then a few words from Haiku about your message (it only gets the first 2,000 characters). The ticket is the first of these it finds:

1. A Linear link in your message, like `linear.app/<workspace>/issue/DEMO-12`.
2. A ticket in capitals in your message, like `DEMO-12`.
3. A ticket in the branch name, in any case, at the start or right after a slash, like `feature/demo-12-fix-login`.

The last two only count with one of your prefixes, so `UTF-8` or a `python-3-upgrade` branch never looks like a ticket. No ticket? You just get the words.

## What it doesn't do

- It doesn't name a session after "hi". If there's no task yet it waits for the next message, and stops trying after the third. With a ticket but no task, you get just the ticket.
- It never holds up your message. If naming fails you get Claude's own name instead, and the reason is in `~/.claude/session-names/last-error.txt`.
- It never replaces a name. `/rename` always wins.
- `/clear` keeps the old name.
- Scripted runs (`claude -p`) don't get named.

## Undoing it

1. In `~/.claude/settings.json`, delete the `UserPromptSubmit` hook that runs `name-session.py`. Leave any other hooks there.
2. Delete `~/.claude/session-names/`. The backups are in there too, so grab anything you want from them first.

Sessions that already have a name keep it.
