---
name: swarm-composer
description: >
  Decide whether a task should go to one agent, a few or many, and write the brief for each.
  Shows the split, the reason and every brief, then waits for a go before launching anything.
  Use when the user types "/swarm-composer", asks whether to use several agents, how many, or how
  to split work between them ("should this be one agent or several", "can we put a few agents on
  this", "split this backlog between agents"), even when the answer looks obvious, or hands over a
  backlog to share out. Not for ordinary feature requests, bug fixes or plans that don't ask about
  splitting the work.
---

# swarm-composer

Agents are great for separate pieces of work, but they get in each other's way on one
connected job. So before launching a bunch of them, we work out how many the task really
wants, write what each one needs to know, and show it. Nothing launches until the user says go.

This session is the lead: it splits the work, launches the agents and puts the results together.

## 1. List the pieces

Read enough of the code to name each piece and its files. If there's no repo to look at, go by
the description and say so. Don't launch agents to do this.

## 2. Ask the four questions

- Can we list the pieces?
- Does each stand alone, without waiting on a choice made in another?
- Does each have its own files, or only read?
- Is each worth a fresh start? Every agent has to read its way in from nothing.

Any "no" keeps those pieces with one agent.

A shared file that only needs a line or two from each piece (a changelog, a version number, an
index) doesn't fail the third question. The lead edits it, no agent does.

## 3. Let the task set the number

One agent per piece that passes, and tiny pieces get grouped. There's no target to hit or stay
under, so say why it came out at that number.

When the answer is one:

- **Small job:** quick edits with nothing left to decide. This session does it from the brief after
  the go, on a branch and not on the default one.
- **Connected feature:** several parts that depend on each other, or a choice still to make, even
  if each part looks small. The brief goes to the `planner` agent and the normal pipeline takes over.

## 4. Same change, many times

One agent does the first piece. We check it, fix the brief if needed, then the rest start. The
first agent counts in the number.

## 5. A backlog

Sort before splitting, and show the sorting as a table:

| Ticket is | It goes to |
| --- | --- |
| Clear and separate | An agent of its own |
| Touching the same files as another, or building on it | One shared agent, working in order |
| Tiny | Grouped with other tiny ones in one agent |
| Vague | Back to the user as a specific question, or a read-only look if they'd rather |
| A big connected feature | The normal pipeline, starting with `planner` |

Vague and pipeline tickets are only listed. They get no brief, don't count in the number and
don't start on this go. A big feature needs the user around, so it gets its own run later. If the
tickets live in a tracker, only read them.

## 6. Show it and wait

Use this format:

```text
Split: 3 agents
Why: ...
Order: all at once (or: 1 first, the rest after we've checked it)
Branches and PRs: ...

Agent 1: short name
- Goal: ...
- You can't see: ...
- Your files: ...
- Leave alone: ...
- Agreed with others: ...
- Done when: ...
- Report back: ...
```

| Line | Holds |
| --- | --- |
| Goal | What's true when it's finished |
| You can't see | Background from this conversation, decisions and why, and anything needed from git-ignored files like `Task.md`, pasted in |
| Your files | The worktree and branch (filled in at launch), then the files it may edit, or "read only" |
| Leave alone | Files others own, shared files the lead edits, and anything not to change |
| Agreed with others | Exact names and shapes shared between pieces, or "nothing shared" |
| Done when | The exact command and the expected result, plus any install step a fresh checkout needs |
| Report back | Files changed, choices the brief didn't cover, anything the others need to know |

- Use `Split: 1 agent` for one. It still gets its brief, even when that's this session or `planner`.
- Every agent gets a full brief, even when they're alike. An agent only sees its own, so never
  write "same as above".
- "Report back:" only shows up inside a brief.
- A read-only look at a vague ticket only gets a brief once the user asks for it.

After the briefs, list:

- any tickets that went elsewhere
- the lead's own jobs
- what the go covers. For work that gets a plan, that's making the worktrees and planning, and
  approving the plan covers the rest. Small jobs skip planning, so the go covers the rest too. The
  rest is building, committing and merging locally (say so if that includes the branch we're on
  now), pushing the branch and opening the draft PR

Then stop and end the turn. Don't launch anything in the same turn.

## 7. Plan first, after the go

The go starts the planning, not the building. We go through every plan together, even when there
are five of them.

- Keep the briefs light: the goal, what's already decided, the files and the safety rules. The how
  belongs in the plan.
- The lead makes a worktree per agent that edits (steps 1 to 5 below), then runs one `planner` in
  each, so every piece gets its own `Task.md`.
- Check the plans against each other for clashes, then bring them one at a time: a few plain
  sentences, then the open decisions with AskUserQuestion.
- If a ticket guards against something that might happen, first ask whether it ever has, with
  dropping the ticket as a choice.
- Once a plan is approved, launch a `general-purpose` agent in that worktree while we go through the
  next one. Tell it the plan is approved, which ticket it's for, and to run `build-plan` on it.
  - **Separate tickets:** the lead first commits that ticket's shared lines (version number,
    changelog) in its worktree, and notes that commit in its `Task.md` as the lead's, so the
    Plan review stage leaves it alone. Then the agent goes all the way to the draft PR. Keep shared
    files out of the plan's steps.
  - **Pieces of one job:** tell it to stop before Ship.

Read-only work and small jobs skip this, so the go covers them to the end. For the same change many
times, only the first piece gets a plan, and approving it covers the repeats too.

With three or more agents, keep one private tracker artifact from launch: what needs the user at
the top, then where each agent is. The lead reads the build log in each `Task.md` for progress. No
buttons or inputs, answers come in chat. Keep chat updates to a line or two that point at it.

## 8. Launch

For agents that edit:

1. Check for work the agents would miss: `git fetch origin`, `git status --porcelain`, then
   `git log --oneline <default branch on origin>..HEAD`. Find the default branch with
   `git symbolic-ref --short refs/remotes/origin/HEAD`, or use `origin/main` or `origin/master`
   when that isn't set. Ignore `.claude/worktrees/` in the status, those are agents' checkouts.
2. Tell the user before launching if the agents would miss any of it. Worktrees never include
   uncommitted work, and they only include our own commits if the starting commit in step 4 does.
3. If the agents need uncommitted work, stop and ask the user to commit it, or to let us.
4. Pick the starting commit:
   - **Pieces of one job** start from the job branch's latest commit. That's our current branch if
     it's already for this job. If not, create it from the default branch on origin, or ask first
     if the job needs commits that aren't there yet.
   - **Separate tickets** start from the default branch on origin. If they need our unpushed work,
     ask first.
5. Make each worktree with `git worktree add -b <branch> <path> <commit>`, in a folder next to the
   repo. Every agent gets its own branch name, or one per ticket if it has unrelated tiny tickets.
   Put the full path in "Your files", and say it's the agent's workspace root: `Task.md`, every edit
   and every git command belong there (`git -C <path>`), never in our own checkout.
6. Launch without `isolation`, since a fresh worktree would miss the `Task.md`. Put the calls for
   one round in the same response so they run together.
7. Tell each agent to commit on its own branch, never push, and report back rather than guess
   when the brief doesn't cover something, since it can't ask the user. The exception is an
   agent running `build-plan`. It only stops for the reasons that skill lists, and on a separate
   ticket it pushes its own branch and opens its own draft PR.

Agents that only read don't need a worktree or a branch. When the split is one agent, `planner`
runs in our own checkout.

For a repeated change, launch the first one alone. Read its diff, run its check and bring it
into the job branch, then start the rest from that new commit so they can see the finished
example.

If an agent fails or two clash, stop launching, find what the brief got wrong, fix it, and show
the new brief before trying again. Give the retry a new branch name, since the old one is taken.

## 9. Finish

- Check each agent only changed its own files: `git diff --name-only <starting commit>..<branch>`.
- **Pieces of one job:** the lead merges each branch into the job branch, edits the shared files,
  and runs the project's full checks on the result. One branch, one PR.
- **Separate tickets:** one branch and one PR each. Tickets that touch the same files or build on
  each other share one agent, branch and PR (and one `Task.md` if they're planned), with separate
  commits per ticket. Tickets grouped only because they're tiny still get one each.
  - **Went through `build-plan`:** the work is already reviewed and the draft is open, so check the
    report and show the link.
  - **Built without a plan:** work in each agent's own worktree, since git won't open the same branch
    in two places. Add that ticket's lines to the shared files, commit, then run the full checks
    there.
- Then one fresh read-only agent per PR reviews the diff against the briefs. Fix what's real, in
  the same place the branch is open, and run the checks again.
- **Pieces of one job that show on screen:** the pieces skipped opening the app, so after those fixes
  run `verifier` once on the job branch. Fix what's broken and run it again. Then have `shipper` open
  the draft with the proof folder and its table of files, or with why it couldn't be checked. Once the pictures
  are on the PR, delete the folder.
- Push each branch and open its PR as a draft, then show the links.
- Skip the review and push steps above for separate tickets that went through `build-plan`, so
  nothing is reviewed or opened twice.
- When several PRs change the same version number, say which order to merge them in. Each later one
  needs main merged in and the next number.
- **Read-only work:** put the reports together into one answer. No merge, no PR.

Leave the worktrees in place and point to `worktree-cleanup` for clearing them out later.
