---
name: build-plan
description: >
  Build an approved Task.md all the way to a draft PR, reviewed against the plan and tested. Use when
  the user types "/build-plan", says go on a plan they've just been shown, asks to pick a build back
  up (half-finished, or built by Codex), or a swarm brief says to run it. Not for planning,
  and not for a feature request with no approved Task.md.
argument-hint: "[path to Task.md] [anything different this time]"
---

# build-plan

We kept pasting the same steps after every plan, so here they are. This session is the coordinator:
it runs the stages and never reviews its own building.

## Defaults

| Setting | Default |
| --- | --- |
| Goes up to | Draft PR, with steps to check it by hand |
| Model | Each agent's own, so don't pass one. Tidy uses `sonnet` |
| Fix rounds | 2 each for Plan review, Test, Try it in the app and Ship |
| Screenshots and recordings | Before and after pictures plus one captioned recording, when the change shows on screen |

Plain words after the command win, for that run only: "stop before Ship", "start at Ship", "use
opus to build", "without recording" (pictures only, so tell `verifier`), "without
screenshots" (which skips stage 5).

This run: $ARGUMENTS

## What the go covers

Building, committing, pushing this branch, opening a draft PR and uploading the proof to its
description. Don't ask again for any of it.

Never post a review or a comment, merge, push the default branch, or change the PR's draft or ready
state.

## Before starting

- **Workspace:** the folder holding `Task.md`. Give every agent its full path, and keep every edit
  and git command in it.
- **Approval:** a go in this conversation, the user typing `/build-plan`, or a swarm brief that says
  so. If the plan has unanswered decisions, ask those first.
- **Branch:** if we're on the default branch, make a feature branch.
- **Leftovers:** stop and ask about uncommitted changes that aren't from this plan or a cut-off run
  (see below), since `git add -A` would sweep them in.

## Where to start

Take the first row that fits:

| What we find | Start at |
| --- | --- |
| The user named a stage | That stage. Log any unfinished earlier ones as skipped and why, so a later run doesn't go back |
| A `## Build log` in `Task.md` | The first stage with no done or skipped line. If they all have one, say it's done. Trust the log and `git log` over memory |
| No log, but the work is there (Codex built it, say). `status` may still be `planning` | Compare the steps with the diff and untracked files, and commit what's there, by step where it splits cleanly. Then Build for the missing steps only, or Plan review if there are none |
| Nothing built | Build |

Picking up any run, first clear what `verifier` left. The `## App check` section in `Task.md` lists
what it made and edited. Clear each line not marked `(cleared)` and mark it, except a finished proof
folder that the build log names:

- Stop a PID only if it's still that process (same command and port). Remove a worktree with
  `git worktree remove --force`, and remove listed containers, databases and rows.
- Put files back from their backups before deleting temp folders. If more than the flag changed,
  save the current file and undo just the flag.
- Leave anything that isn't listed, since another build's can look just like ours.

Then, if a run was cut off during:

- **Build:** don't commit a half-done step as done. Build carries on from the first step without a
  commit.
- **Plan review:** uncommitted fixes for `## Review findings` belong to this plan. Carry on from
  the last round in the build log.
- **Test:** uncommitted non-test changes may be one of `tester`'s deliberate breaks. Save the diff
  outside the repo, restore those files from the last commit and run Test again.
- **Try it in the app:** if a fix round had started here and the log has no line for its commit,
  uncommitted changes are that fix, so finish and commit it, then run Test, `reviewer` if behaviour
  changed, and `verifier`. Otherwise save the diff outside the repo and restore those files from the
  last commit. Then carry on with Test if that line is there, or run the stage again if not.

If the branch already has an open PR, Ship pushes to it instead of opening another. Only change its
description if asked, to add, swap or remove our proof, or to add what's still broken or couldn't
be checked. Read the live one first and keep what's there.

## The build log

After every stage, add one line to `## Build log` in `Task.md`: the stage, done or skipped and why,
and the last commit. It's what survives a usage limit or a compacted conversation.

- As each fix round starts, add a line like `Fix round 1 started: Test`. It counts in later
  runs too, but only a done or skipped line finishes the stage.
- When told to stop before a stage, leave its line out so the next run starts there.
- Agents move `status` as they go, so correct it after a skip. A finished run ends on `shipping`.

## Stages

| Stage | Who runs it | Skipped when | What comes out |
| --- | --- | --- | --- |
| 1. Build | `implementer` (after `design-implementer` if `Task.md` has a Figma link) | Every step is built | A commit per step, evidence lines in `Task.md` |
| 2. Plan review | `reviewer`, fixes by `implementer` | Never | Verdict and fixes |
| 3. Tidy | One fresh `general-purpose` agent | Only wording changed | One commit |
| 4. Test | `tester` | Only wording changed | Committed tests, and proof they can fail |
| 5. Try it in the app | `verifier` | Nothing changed on screen, or told to | works, broken or couldn't check, with a proof folder |
| 6. Ship | Coordinator, then `shipper` | Told to stop before it | Draft PR link |
| 7. Check by hand | Coordinator, or `verify-branch-locally` for an app with a local stack | Nothing a person could see or run | Numbered steps |

Run them in order and wait for each one. Say one short line in chat as each finishes, and never
guess the cost.

In every stage, if a fix changes behaviour, run `reviewer` on it again. Read any other fix ourselves,
and Tidy's commit too.

"Only wording" means docs, comments or copy. A skill or agent prompt isn't wording, and trying it
for real is its test.

### 1. Build

Tell the builder to commit each step once its check passes, new files included, then any fixes from
the final lint, and never push.

### 2. Plan review

- If there's a ticket, give `reviewer` its text too, with any agreed wording. Anything that differs
  from it is a finding, unless the plan says why.
- Check each finding against the code ourselves. Drop the wrong ones and say why in the build log.
- Write the rest under `## Review findings` in `Task.md` first, so they survive a cut-off.
- Send them all to `implementer` at once. Say the steps are built and only these need fixing, as
  their own commit.
- If the work has no red-green evidence, tell `reviewer` that Test proves the tests later, so it
  shouldn't revert anything or report the missing evidence.

### 3. Tidy

One pass over this branch's diff only. Behaviour stays the same, and the tests run again after.

- Delete comments, unless someone would likely break the code without one. Keep those to a line or
  two. Docstrings that only repeat a name go too.
- If a comment excuses a workaround, fix the workaround. If we can't, put it in the final report.
- Fix tests that only restate the code, remove duplicates and merge near-identical ones.
- Reuse helpers that already exist.
- Remove return values nobody uses.
- Fix unclear names, and any name that means two different things. Don't ask, just list the renames.
  Leave names the plan or another piece relies on.

### 4. Test

- Tell `tester` to commit its tests, and to run the changed thing once for real where that's safe
  and local. Its tests come after Tidy, so pass on the Tidy rules too.
- If the change shows on screen, tell it to leave opening the app to stage 5.
- A bug goes back to `implementer`, who commits the fix before `tester` runs again.

### 5. Try it in the app

A change can pass review and tests and still look broken, so `verifier` opens it and keeps proof.
Give it the workspace path and let it pick what to check.

- **broken** goes in the build log, with what was seen, before anything is fixed. Then it goes to
  `implementer` as a fix round. Log its commit (`Fix round 1 committed: <sha>`), then run Test,
  `reviewer` if behaviour changed, and `verifier` again.
- **couldn't check** doesn't use a fix round or stop the run. Log why, give it to `shipper` for the
  description, and put it near the top of the final report.
- Put the result, commit and proof folder in the build log. If a later run finds the folder gone
  and the proof isn't on the PR, or the screen changed since that commit, run the stage again.
- A new run's proof replaces the old folder, so delete the old one.
- Stopping before Ship? Keep the folder and give its path.

### 6. Ship

1. Run the project's full checks ourselves, and keep the command and result.
2. `git status --porcelain` has to be empty, and every file the steps name has to be in the branch's
   diff.
3. Give `shipper` the ticket from `Task.md`, this conversation or the brief, or say there is none.
   Give it the proof folder and its table of files too, or why the app couldn't be checked.
4. Local `HEAD` has to equal the PR's `headRefOid`, which catches a file left out of the push.
   With proof, read the live description and check every file shows as an uploaded link, then
   delete the folder and log that it was uploaded and deleted. If an upload failed, `shipper`
   already retried, so don't try again: keep the folder and give its path in the report.
5. Wait for CI with `gh pr checks <number> --watch`. It can find no checks right after a push, so
   look again. If the repo has no CI, say so in the report.
6. If a check fails, here or in CI, see if it fails the same way on main (use a temporary worktree,
   don't switch branches). If it does, leave it alone and say so in the PR description and the
   report. If not, it goes back to `implementer` as a fix round. Push each fix and compare the
   commits again. If a fix changes the screen, run stage 5 again. Once that result is final, have
   `shipper` swap in the new proof, or take the old one out if `verifier` couldn't check, then
   repeat step 4.

### 7. Check by hand

At most five numbered steps, each with what to do and what to see. Only include things that would
look different on main, and don't repeat what the proof already shows. Hand screenshots over as
files, never commit them.

## When to stop

Once it's running, these are the only reasons:

- The plan doesn't match the code, or an agent added `## Blocked`, and the way round it would change
  the Goal.
- The next action is destructive, touches secrets or security settings, or goes outside this folder
  in a way the go doesn't cover.

For anything else, make the simplest choice that fits the plan, log it and carry on.

## When fixes run out

Once a stage has used its fix rounds, stop fixing and carry on to the draft PR, even with a real
bug, a missing requirement or a failing check left. Don't hide it:

- Give `shipper` the list, so the PR description says plainly what's broken. If CI still fails, add
  that after.
- Put it first in the final report.

Smaller leftovers only go in the report.

## In a swarm

There's no user to ask, so report to the lead instead. Chat updates only go in the build log.

Pieces of one job skip stage 5, since only the merged result is worth opening. Say so in the report,
so the lead knows to run `verifier` on the job branch.

## Final report

Keep it short, and only name checks that ran, with results:

- the PR link, and what changed in a sentence or two
- each stage, done or skipped and why
- what Plan review, Test and `verifier` found, and what we did
- renames, and choices we made
- anything left open
- the steps to check it by hand
- one line saying `review-my-pr` is there for a review in the user's style
