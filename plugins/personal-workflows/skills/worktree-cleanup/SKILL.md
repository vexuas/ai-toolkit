---
name: worktree-cleanup
description: Audit a repo's git worktrees and local branches, work out which ones are stale (PR already merged to main, shipped release, superseded snapshot), present a keep/remove table, and only then delete what vexuas approves. Use whenever vexuas says "clean up worktrees", "audit my worktrees/branches", "which worktrees are stale", "prune merged branches", "/worktree-cleanup", or complains about too many worktree folders, even if he doesn't say "stale". Never touches remote branches.
---

# worktree-cleanup

Two-pass audit, then a confirmed delete. Pass one is the worktrees, pass two is the local
branches left without a worktree. Each pass ends in a table, and nothing is deleted until
vexuas says go. The audit is read-only and safe to run any time.

## Why the obvious checks don't work here

With squash merges, `git branch --merged` reports nothing and a branch's commits
never become ancestors of main. "Merged" has to come from the PR itself: `gh pr list --head
<branch> --state all` gives the state, the base branch and the merged head SHA. A branch is
stale when its PR is `MERGED` into main *and* the local tip still equals that PR's
`headRefOid`, which proves nothing was committed after the merge.

A `MERGED` state alone is not enough. Check `baseRefName`: a PR merged into a feature or
POC branch never
reached main, and the main-targeted twin may have been closed as superseded.

## Pass 1 and 2: run the audit script

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/audit.py" | column -t -s $'\t'   # from inside the repo
python3 "${CLAUDE_SKILL_DIR}/scripts/audit.py" /path/to/repo --json
```

It fetches with prune, then emits one row per local branch, plus one per detached worktree, with: worktree (if any), remote
state (`tracked` / `gone` / `none`), dirty path count, PR number/state/base/merge date,
whether the tip equals the PR head, release tags containing the tip, other remote branches
containing the tip, and a suggested verdict. Verdicts come in three flavours:

- `remove: …` — the facts are conclusive. Merged to main with tip at the PR head, a shipped
  release branch (with no worktree) whose tip a `vX.Y.Z` tag keeps reachable, or a no-PR
  branch whose touched files are byte-identical to main.
- `keep: …` — a standing `<repo>-release` worktree (always, see below), open PR, a release branch with only `-rc` tags (still in regression), or a
  worktree with nothing committed yet (vexuas opens worktrees mid-session; they are not stale).
- `review: …` — needs a judgment call. Any worktree with uncommitted changes lands here, even when its PR merged. The script lists why in the `reasons` column.

Treat the `remove` verdicts as settled and spend the effort on the `review` rows.

**Never remove a `<repo>-release` worktree**, even when its branch has shipped. A folder
with that name is a standing worktree that gets reused for each release cut, so it is
infrastructure, not a stale branch. Leave it out of every table and removal command; the
script already marks it `keep`. The script treats branches named like an ISO week
(`2026-W03`) as release branches: with no worktree they are fair game once a final
`vX.Y.Z` tag covers them. A repo that names neither thing this way is unaffected.

## Resolving `review` rows

**PR closed without merge.** Read the closing comment (`gh pr view N --json comments`).
The usual outcomes: vexuas closed it as too stale to revive, it was split into a stack that
merged, or it was superseded by another approach. In all three the worktree and local
branch can go. Say in the table whether the remote branch stays on origin, because that
is what makes the removal reversible.

**PR merged into a non-main base.** Find out whether that base reached main (`gh pr list
--head <base>`), and whether a main-targeted twin exists and what happened to it. If the
work never landed on main, the local copy is still redundant as long as the commits live
on a remote branch (`other_remotes_containing`). Flag it as outside the strict "merged"
definition so vexuas can decide.

**No PR, content differs from main.** These are snapshots: `backup/*`, `demo/*`,
`feature/temp`. The script already compared the files the branch touched against main.
When they match, the branch is a pre-squash or pre-review copy of work that landed. When
they differ, look for the PR that actually shipped the work (same commit subjects, a
branch deleted around the same date) and diff against that PR's head SHA; the object is
usually still in the local store even after the branch is gone. Old release branches that
show commits `git cherry` cannot match on main are normally conflict-resolved
cherry-picks; confirm the ticket's PR merged to main and move on.

**No shared history with main.** There is nothing to compare against, so look at the commits
themselves (`git log <branch>`) and ask before removing.

**Detached worktrees.** Usually a leftover from an interrupted `/review-my-pr`. When the
reason says its commits are on no branch or tag, stop and ask. There is no branch to delete,
so removing one is just `git worktree remove <path>`.

**Dirty worktrees.** These usually hold only untracked tool leftovers
(`.agents/skills/`, `.codex/`) or a regenerated file. Look at the sample the
script prints, and run `git -C <worktree> status --porcelain` for the full list. Hand-edited tracked files or untracked source files mean stop and ask.

## The table

Group rows by decision, not alphabetically, so vexuas can scan the removals as one block.
Short worktree names (the part after `<repo>-`, or the folder name for an agent's), PR number, merge date, and a one-line
reason for anything outside the strict definition:

| Worktree | Branch | PR | Merged |
|---|---|---|---|

Separate tables for "merged to main", "outside the strict definition but safe", and
"keep". Offer the exact removal command and stop. vexuas answers with a go, sometimes with
exclusions ("except feature/temp"), so keep the branch list editable.

## Deleting, once approved

Worktrees first, each followed by its branch. `-D` is needed for every branch, because squash
merges leave git thinking they are unmerged. Leave `--force` off: git then refuses to remove a
worktree with uncommitted changes, which catches edits made since the audit. Add it only for a
specific dirty worktree whose files vexuas has seen and agreed to lose.

The loop copies any `Task.md` out first, because git deletes ignored files without asking.

```bash
cd <repo-root>
for br in <branches>; do
  dir=$(git worktree list --porcelain | awk -v b="branch refs/heads/$br" '/^worktree / { p = substr($0, 10) } $0 == b { print p }')
  [ -n "$dir" ] || { echo "SKIP $br (no worktree)"; continue; }
  [ ! -f "$dir/Task.md" ] || { mkdir -p ~/.claude/weekly-retro/notes && cp "$dir/Task.md" ~/.claude/weekly-retro/notes/"$(date +%F-%H%M%S)-$(basename "$dir")-$(echo "$br" | tr / -)".md; } || { echo "SKIP $br (could not keep Task.md)"; continue; }
  git worktree remove "$dir" && git branch -D "$br" && echo "OK $br ($dir)"
done
git worktree prune
```

The path comes from git because worktrees aren't all in one place: vexuas's sit next to the repo,
and the ones agents use are inside it, under `.claude/worktrees/`. A detached worktree has no
branch, so remove it by its path from `git worktree list`. If it has a `Task.md`, copy that to
`~/.claude/weekly-retro/notes/` first, named with the date, time and folder like in the loop.

Orphan branches are a single `git branch -D a b c`. Never delete remote branches; the
remote copy is what makes every one of these removals reversible, and the ones already
`gone` were deleted by GitHub on merge.

Finish by listing what remains so the before/after is visible. A branch that appeared mid-
session (vexuas opens worktrees while you work) is not stale by definition; leave it and say
so.
