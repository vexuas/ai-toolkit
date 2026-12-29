# Scheduled tasks, for reference

Generalised copies of nine scheduled task prompts. They are here to copy from when setting up a task on a personal laptop, not to run as they are.

Every name, channel id, database id and file key is replaced with a `<PLACEHOLDER>`. One helper script is included: `board.py`, the state machine behind `hourly-pr-review-watch`, with its config blanked. The other helper scripts are not included. Each file says what its script did, so it can be rebuilt.

## How a task is stored

- The prompt lives at `~/.claude/scheduled-tasks/<task-id>/SKILL.md`, with `name` and `description` frontmatter.
- The schedule is not in that file. It is given as a cron expression when the task is created (ask Claude to schedule it).
- State, config and helper scripts sat in a sibling folder named `_<something>/` so the task folder held only the prompt.

## The nine tasks

Eight files, because `sprint-topics-digest.md` covers two tasks.

| File | Schedule (cron) | What it did |
| --- | --- | --- |
| `daily-pr-review-digest.md` | Weekdays 11:00 (`0 11 * * 1-5`) | Posted open PRs with no review yet to a chat channel, pinging requested reviewers |
| `hourly-pr-review-watch.md` | Weekdays 10:00, 13:00, 16:00, 20:00 (`0 10,13,16,20 * * 1-5`) | Drafted a review for every PR awaiting mine and left it as my pending GitHub review |
| `hourly-bug-triage.md` | Every hour at :50 (`50 * * * *`) | First pass on new unassigned bug tickets, one comment per ticket, with a dated digest as the log |
| `sprint-topics-digest.md` | Thursday 16:00 (`0 16 * * 4`) and Monday 11:00 (`0 11 * * 1`) | Read the sprint page, linked each topic to its ticket and spec, posted the list; the Monday run marked what was new |
| `weekly-flag-digest.md` | Monday 10:30 (`30 10 * * 1`) | Ran saved dashboard queries, wrote the rows to files, and ran a script that rendered and posted the digest |
| `weekly-retro-digest.md` | Monday 19:00 (`0 19 * * 1`) | Read the week's goals from a planning page; a script pulled retro action items from a board, posted them and rewrote a pinned canvas |
| `design-change-tracking.md` | Weekdays 11:30 (`30 11 * * 1-5`) | Checked design files for new versions, committed changes to a history repo, posted what changed |
| `weekly-prd-to-ticket-drafts.md` | Monday 11:00 (`0 11 * * 1`) | Ran the `linear-ticket-writer` agent (not included in this repo) on each spec linked from an index page and merged the plans into one file |

## Patterns worth keeping

These held up across all nine and are the part most worth copying.

- **The script formats and posts; the agent only fetches.** Where the output had to look the same every week, the agent copied rows into files verbatim and one script did all the rendering and posting. The prompt says "never retype, summarise, reorder or improve".
- **Targets live in files.** The channel id sat in a `target_channel` file, so a dry run could point at a DM without touching the prompt.
- **A `mode` file switches dry run on.** `dry-run` prints the message and posts nothing.
- **No partial output.** If a source fails, nothing is posted and the report says which step failed and what was and was not read.
- **One retry at most.** "Do not improvise another data path."
- **Post as a bot, never as yourself.** The bot token sits in a `chmod 600` file. If it is missing the task stops. It is never echoed, written to a log, or passed to a subagent.
- **Chat connectors can rewrite formatting.** Posting straight to the chat API with `curl` and `jq --rawfile` kept the layout exact.
- **A lock file for anything hourly.** A late scheduler run and a manual run can overlap; a lock older than 90 minutes is treated as stale.
- **Clean checkout for anything that reads code.** A detached worktree at `origin/main` in the task's own folder, removed at the end. Never touch worktrees outside that folder.
- **Every step idempotent.** Catch-up runs after the laptop sleeps are normal.
- **One-line report.** What was posted where, or the exact error.
- **Quiet unless needed.** A desktop notification only when something needs a person.
