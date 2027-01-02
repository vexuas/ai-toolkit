# personal-workflows

My development workflow as a Claude Code plugin.

We don't want to start every stage by hand, so a feature goes in through `/plan-only` with what we want built. Answer its questions, say go, and `build-plan` takes it to a draft PR. It stops there, so I can run `review-my-pr` when I want it. The defaults are at the top of `build-plan`, and plain words change them for one run, like `/build-plan use opus to build`.

**Feature pipeline** (agents, handing off through a git-ignored `Task.md`), for when we only want one stage:
`planner` → `design-implementer` (if there's a Figma design) → `implementer` or `step-implementer` → `reviewer` → `tester` → `verifier` (if it shows on screen) → `shipper` → `pr-resolver`.

A change can pass review and tests and still look broken, so `verifier` opens the app and tries it. It takes before and after pictures, boxes the small changes in red and records the whole flow with captions. They all go in the PR description, then the local files get deleted. If an app is hard to start, running `/run-skill-generator` in that project helps.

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

**Needs:** `gh` signed in, and lint, type-check and test commands listed in each project's `CLAUDE.md`. `design-implementer` also needs the Figma connector. `verifier` needs Node and a `gh` new enough to have `--attach`. `idea-shaper` needs the Notion connector to save, without it the brief stays in chat.
