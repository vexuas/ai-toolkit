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

**Needs:** `gh` signed in, and lint, type-check and test commands listed in each project's `CLAUDE.md`. `design-implementer` also needs the Figma connector.
