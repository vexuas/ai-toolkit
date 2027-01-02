---
name: build-plan
description: >
  Build an approved Task.md all the way to a draft PR: build, review against the plan, test, tidy,
  ship and write the steps to check it by hand. Use when the user types "/build-plan", says go on a
  plan they've just been shown, asks to pick a build back up (half-finished, or built by another
  agent like Codex), or a swarm brief says to run it. Not for planning, and not for a feature
  request with no approved Task.md.
argument-hint: "[path to Task.md] [anything different this time]"
---

# build-plan

We kept pasting the same list of steps after every plan, so this is that list. Once a plan is
approved, one go takes it to a draft PR.

This session is the coordinator. It runs the stages and never reviews its own building.

## Defaults

| Setting | Default |
| --- | --- |
| Goes up to | Draft PR, with steps to check it by hand |
| Model | Each agent's own. Tidy uses `sonnet` |
| Fix rounds | 2 per review or test stage |
| Screenshots and recordings | None |

Plain words after the command win, for that run only: "stop before Ship", "start at Ship", "use
opus to build", "with screenshots".

Only pass a model on the agent call for Tidy, or when the user named one. It overrides the agent's
own.

This run: $ARGUMENTS

## What the go covers

Building, committing, pushing this branch and opening a draft PR. Don't ask again for any of it.

Never post a review or a comment, merge, push the default branch, or change the PR's draft or ready
state.

## Before starting

- **Workspace:** the folder holding `Task.md`. Give every agent its full path, and keep every edit
  and git command in it.
- **Approval:** a go in this conversation, the user typing `/build-plan`, or a swarm brief that says
  the plan is approved. If the plan has open decisions with no answer, ask those first.
- **Branch:** if we're on the default branch, make a feature branch.
- **Leftovers:** if there are uncommitted changes that aren't part of this plan, stop and ask.
  `git add -A` would sweep them in.

## Where to start

Take the first row that fits:

| What we find | Start at |
| --- | --- |
| The user named a stage | That stage |
| A `## Build log` in `Task.md` | The first stage with no line. If they all have one, say it's done. Trust the log and `git log` over memory |
| No log, but the work is there (Codex built it, say). `status` may still be `planning` | Compare the steps with the diff and any untracked files, and commit what's there, by step where it splits cleanly. Then Build for the missing steps only, or Plan review if there are none |
| Nothing built | Build |

If the branch already has an open PR, Ship pushes to that one instead of opening another. Leave its
description alone unless asked.

## The build log

After every stage, add one line to `## Build log` in `Task.md`: the stage, done or skipped and why,
and the last commit. Choices the plan didn't cover go there too. It's what survives a usage limit or
a compacted conversation.

- If we were told to stop before a stage, leave its line out so the next run starts there.
- Agents move `status` as they go. Fix it after a skip. A finished run ends on `shipping`, since the
  PR still has to be reviewed.

## Stages

| Stage | Who runs it | Skipped when | What comes out |
| --- | --- | --- | --- |
| 1. Build | `implementer` (after `design-implementer` if `Task.md` has a Figma link) | Every step is already built | A commit per step, evidence lines in `Task.md` |
| 2. Plan review | `reviewer`, fixes by `implementer` | Never, it's the only review | Verdict, what was fixed, what's left |
| 3. Test | `tester` | Only wording changed | Committed tests, and proof they fail when the code is broken |
| 4. Tidy | One fresh `general-purpose` agent | Only wording changed | One commit, list of renames |
| 5. Ship | Coordinator runs the full checks, then `shipper` | Told to stop before it | Draft PR link, pushed commit matches local |
| 6. Check by hand | Coordinator, or `verify-branch-locally` for an app with a local stack | Nothing a person could see or run | Numbered steps |

Run them in order and wait for each one. Say one short line in chat as each finishes, and don't
guess what the run will cost.

"Only wording" means docs, comments or copy. A skill or agent prompt isn't wording, and trying it
for real is its test.

### 1. Build

Tell the builder to commit each step once its check passes, new files included, and never push. To
resume, start at the first step without a commit.

### 2. Plan review

- Send all the findings to `implementer` at once. Say the steps are built and only these need
  fixing, as their own commit.
- Run `reviewer` again only if a fix changed behaviour. Otherwise read the fix ourselves.
- If the work has no red-green evidence, tell `reviewer` that Test comes next and proves the tests,
  so it shouldn't revert anything.

### 3. Test

- Tell `tester` to commit its tests, and to run the changed thing once for real where that's safe
  and local.
- A bug in the code goes back to `implementer`, then `tester` again.

### 4. Tidy

One pass over this branch's diff and nothing else. Behaviour stays the same, and the tests run again
after.

- Remove comments that don't earn their place.
- Fix tests that only restate the code.
- Reuse helpers that already exist.
- Fix unclear names without asking, and list the renames. Leave names the plan or another piece
  relies on.

### 5. Ship

1. Run the project's full checks ourselves. Keep the command and the result.
2. `git status --porcelain` has to be empty, and every file the steps name has to be in the branch's
   diff.
3. Give `shipper` the ticket from `Task.md`, or say there is none.
4. Local `HEAD` has to equal the PR's `headRefOid`. That's what catches a file left out of the push.
5. Wait for CI with `gh pr checks <number> --watch`. Right after a push it can say there are no
   checks yet, so look again before deciding the repo has no CI. If it has none, say so in the report.
6. A failure goes back to `implementer`, up to the same two rounds. Push each fix and compare the
   commits again.

### 6. Check by hand

At most five numbered steps, each with what to do and what to see. Only include things that would
look different on main. Hand screenshots over as files, never commit them.

## When to stop

Once it's running, these are the only reasons:

- The plan doesn't match the code, or an agent added `## Blocked`, and the way round it would change
  the Goal.
- The next action is destructive, touches secrets or security settings, or goes outside this folder
  in a way the go doesn't cover.

For anything else, make the simplest choice that fits the plan, log it and carry on.

## When fixes run out

After two fix rounds on a stage, stop fixing and carry on to the draft PR, even with a real bug, a
missing requirement or a failing check left. Don't hide it:

- Give `shipper` the list, so the PR description says plainly what's broken. If CI is what's still
  failing, add that to the description too.
- Put it first in the final report.

Smaller leftovers only go in the report.

## In a swarm

There's no user to ask, so report back to the lead instead. Chat updates only go in the build log.

## Final report

Keep it short, and only name checks that ran, with their result:

- the PR link, and what changed in a sentence or two
- each stage, done or skipped and why
- what the reviews found and what we did about it
- renames, and choices we made
- anything left open
- the steps to check it by hand
- one line saying `review-my-pr` is there for a review in the user's style
