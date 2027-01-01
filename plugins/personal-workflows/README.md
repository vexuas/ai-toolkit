# personal-workflows

My development workflow as a Claude Code plugin.

**Feature pipeline** (agents, handing off through a git-ignored `Task.md`):
`planner` → `design-implementer` (if there's a Figma design) → `implementer` or `step-implementer` → `reviewer` → `tester` → `shipper` → `pr-resolver`. `feature-builder` says which one comes next.

**Skills**

| Skill | Use it to |
| --- | --- |
| `plan-only` | Plan a feature into `Task.md` and stop |
| `vexuas-review` | Review a PR or the current branch in my voice |
| `review-my-pr` | Review my own PR and leave the result as a pending review |
| `verify-branch-locally` | Get hand-runnable steps that prove a branch works |
| `worktree-cleanup` | Find stale worktrees and branches, delete only what I approve |
| `swarm-composer` | Decide between one agent and several, with a brief for each, and launch only on my go |
| `weekly-retro` | Find the corrections I keep giving and fix them for good, changing only what I approve |

We end up giving the same corrections in different sessions, so `weekly-retro` looks back for them. It reads the local Claude Code transcripts, so it only works on the laptop, and what it keeps stays in `~/.claude/weekly-retro/`.

**Running it weekly:** run it by hand the first few times, so we can see whether it's worth having. Once it's useful:

- In the Claude desktop app, open the Code tab, go to Scheduled (it may say Routines) and make a weekly task with the prompt `/weekly-retro`.
- It has to be a local task ("Only on this computer", or "Local"), since cloud ones can't see this laptop's transcripts.
- Open that run's session to say yes or no to what it suggests.

**Guardrails:** some things I never want Claude doing for me, even with permission prompts off. So in every project, the plugin blocks:

- pushing to `main`, `master`, `develop` or the repo's default branch
- merging a PR
- switching a PR between draft and ready
- submitting a PR review

You can still do all of those yourself. It reads the command before it runs, so it catches mistakes, but it isn't a security wall.

Working straight on main in some repo? Turn the blocks off there by running this yourself (Claude isn't allowed to):

```bash
git config personal-workflows.allowRiskyActions true
```

To turn them back on, run `git config --unset personal-workflows.allowRiskyActions`.

**Needs:** `python3`, `gh` signed in, and lint, type-check and test commands listed in each project's `CLAUDE.md`. `design-implementer` also needs the Figma connector.
