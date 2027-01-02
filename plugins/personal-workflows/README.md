# personal-workflows

My development workflow as a Claude Code plugin.

**Feature pipeline** (agents, handing off through a git-ignored `Task.md`):
`planner` → `design-implementer` (if there's a Figma design) → `implementer` or `step-implementer` → `reviewer` → `tester` → `shipper` → `pr-resolver`. `feature-builder` says which one comes next.

We kept pasting the same steps after every plan, so `build-plan` runs them all in one go. It stops at the draft PR, so I can run `review-my-pr` when I want it. The defaults are at the top of the skill, and plain words change them for one run, like `/build-plan use opus to build`.

**Skills**

| Skill | Use it to |
| --- | --- |
| `idea-shaper` | Turn a few-word idea into a one-page brief, and save it to Notion only on my yes |
| `new-project` | Start a website or Node bot from a brief or my answers, with checks, CI and a `CLAUDE.md` from day one |
| `plan-only` | Plan a feature into `Task.md` and stop |
| `build-plan` | Build an approved `Task.md` through to a draft PR |
| `vexuas-review` | Review a PR or the current branch in my voice |
| `review-my-pr` | Review a PR on GitHub. On mine it posts the review, on someone else's it leaves it pending for me to submit |
| `verify-branch-locally` | Get hand-runnable steps that prove a branch works |
| `worktree-cleanup` | Find stale worktrees and branches, delete only what I approve |
| `swarm-composer` | Decide between one agent and several, with a brief for each, and launch only on my go |
| `weekly-retro` | Find the corrections I keep giving and fix them for good, changing only what I approve |

We end up giving the same corrections in different sessions, so `weekly-retro` looks back for them. It reads the local Claude Code transcripts, so it only works on the laptop, and what it keeps stays in `~/.claude/weekly-retro/`.

**Running it weekly:** run it by hand the first few times, so we can see whether it's worth having. Once it's useful:

- In the Claude desktop app, open the Code tab, go to Scheduled (it may say Routines) and make a weekly task with the prompt `/weekly-retro`.
- It has to be a local task ("Only on this computer", or "Local"), since cloud ones can't see this laptop's transcripts.
- Open that run's session to say yes or no to what it suggests.

**Needs:** `gh` signed in, and lint, type-check and test commands listed in each project's `CLAUDE.md`. `design-implementer` also needs the Figma connector. `idea-shaper` needs the Notion connector to save, without it the brief stays in chat.
