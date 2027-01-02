---
name: verify-branch-locally
description: >
  Verify a feature branch by hand on the project's local stack and come away with
  screenshots or a recording to attach to the PR. Discovers real fixture data in the
  local database, gathers the files to test with, and produces numbered steps for each
  scenario. Use when the user says "how do I test this locally", "I want
  screenshots for the PR", "verify this branch by hand", or asks which local data to
  use. This is the MANUAL evidence-gathering path. Never changes application code.
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash(git *)
  - Bash(psql *)
  - Bash(lsof *)
  - Bash(rg *)
  - Bash(mkdir *)
  - Bash(file *)
  - Bash(ls *)
  - Bash(mktemp *)
---

# Verify a branch locally

Produce a hand-runnable test that proves a branch's behaviour on the local stack, plus
the files and URLs to do it with. The deliverable is numbered steps the user can follow
without thinking, not a description of the feature.

**Input:** a ticket id, a branch, or a sentence describing the behaviour that should
change. If none is given, infer from the current branch and say what you inferred.

## 1. Establish where the code is

The user works across many worktrees and they drift, so never assume the branch is in
the current directory.

- `git worktree list` to see them all, then `git branch --show-current` and
  `git log --oneline -1` in the likely one.
- State the path to run the stack from. If the branch is not where the user expects,
  lead with that before anything else.

## 2. Confirm the stack, do not assume it

Work out the project's services, ports and start commands from its README, `CLAUDE.md`,
compose file and manifest scripts, and list them in a table:

| Service | Port | Start with |
| --- | --- | --- |
| `<database>` | `<port>` | `<command, or "usually already up">` |
| `<backend>` | `<port>` | `<command>` |
| `<frontend>` | `<port>` | `<command>` |
| `<worker or job runner>` | `<port>` | `<command>` |

Check each is actually listening with `lsof -nP -i :<port>`.

Background workers matter most. If the feature depends on a job, queue or scheduler and
it is not running, the change sits there looking like a bug in the branch.

Read the database connection from the project's own `.env` or config, and say which
database it is when there is more than one (a native one and a containerised one, say).
Never print credentials back.

## 3. Find real fixture data before building any

Reuse what is already there. Query for it, do not guess.

- Which records hold the data the feature works on, and **do they carry the fields the
  feature matches on?** Check the values. A record with one identifier and a null second
  one cannot satisfy a rule that needs both, and local data is full of those.
- Are there empty parent records already set up? Those are the cleanest targets and they
  dodge the traps in hand-creating one.
- If nothing fits, say so plainly rather than offering something that cannot work, then
  say what to build. Creating records by raw SQL often breaks the UI, so route the user
  through the app's own form or API.

Report the exact ids and values to look for.

## 4. Work out what actually demonstrates the change

For every candidate scenario answer one question first:

> Would this look different on main?

If no, it is not a demo. Say so and drop it. This is the easiest mistake to make and the
most expensive, because it produces a confident test that proves nothing.

Then say which half of the change each scenario exercises. If some of the behaviour has
no UI surface at all, state that up front and give SQL instead. Never describe a
database-only change as something to screenshot.

## 5. Give numbered steps

At most two scenarios, each a numbered list. Every step carries:

- the exact URL to act on, with ids filled in
- which file or input, in which order, and its path on disk
- the page URL to open, ids filled in
- what to look for, named by the exact values from step 3
- what the same step shows on main, so the user knows what is being proved

## 6. Gather the files

Test files and screenshots pile up, so each check gets one fresh folder from `mktemp -d`.
Print `open <folder>` with the real path so the user can find it, and ask them to save their
screenshots and recordings there too.

If the scenario needs files, collect real ones into it, one subfolder per scenario, with the
order in each filename. Take them from wherever the project keeps them locally (a fixtures
folder, local object storage). If that needs credentials, read them from the project's
`.env` and never print them.

Confirm each file is the type it claims with `file`.

## 7. Traps to check before the user starts

Surface any that apply, with the value to use:

- **Feature flags** gating the behaviour, and their current local state. Flags often
  differ between local and deployed environments.
- **Fields that pick a view rather than a value.** Some inputs decide which section
  renders, so the data can be correct while the page shows nothing. Read the resolver
  rather than guessing the direction.
- **Live versus stored reads.** Work out whether the surface reads current data or a
  persisted result. A feature that refreshes a stored result may be invisible on a page
  that derives everything live.
- **Anything that makes a record invisible to the code path**, such as a partial
  earlier run that wrote an empty payload, regardless of the feature.

## 8. Verify at the right layer

Give a SQL query that proves the outcome independently of the UI, so a real failure is
distinguishable from a rendering or filtering issue.

## 9. Attach and clean up

Once the user says they're done, offer to add their screenshots and recordings to the PR
description, and say the folder gets deleted afterwards. Only upload after a yes, and never
the test files from step 6. Uploads can't be counted on to be deletable, so open each one
first and check nothing private is in it.

- Save the live description with `gh pr view --json body --jq .body > <folder>/body.md`. Leave
  out `2>&1`, since that would put `gh`'s hints in the description. If it fails, stop there,
  since editing from an empty file would wipe the description.
- Add each picture to that file as `![caption](./after.png)`, leaving the rest as it is.
- From the repo, run `gh pr edit --body-file` with one `--attach` per file, all with full
  paths. Each `./` link becomes the uploaded one.
- Check the live PR. If a file never uploaded, take out its `./` link with another
  `gh pr edit`, and say which.
- Delete the folder only if every screenshot and recording is on the PR. Otherwise keep it and
  give its path.

If there's no PR or they say no, leave the folder and give its path. Never delete anything
outside that folder.

## Rules

- **Verify every claim against the code or the database before stating it.** Read the
  function, do not infer from its name. A confident wrong step costs more than a missing
  one.
- If a step cannot work, say so rather than writing it hopefully.
- **Do not change application code.** This is a verification pass. Reading is fine,
  editing is not.
- Prefer reusing fixtures over creating them, and say when a fixture is unusable and why.
