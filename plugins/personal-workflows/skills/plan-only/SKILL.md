---
name: plan-only
description: Plan a feature with the Planner subagent and stop at Task.md — no implementation (hands off to Codex or Copilot).
argument-hint: "[ticket ID + feature description]"
disable-model-invocation: true
---

Use the feature-builder agent to guide you on how to use subagents, then use the
Planner subagent to explore the codebase and plan this feature. The Planner writes
Task.md at the workspace root — that is the ONLY file allowed to change in this
whole session.

The implementer reading Task.md (usually Codex) only sees AGENTS.md, not
CLAUDE.md or other Claude-only instruction files. So Task.md must spell
out any repo rules that apply to the change — e.g. a lint rule that must be fixed by
refactoring and never silenced, the exact lint/type-check/test
commands per touched project, and relevant frontend/backend conventions.

After the Planner hands back Task.md:
1. Use AskUserQuestion to raise any clarifications or open decisions.
2. If I ask for changes, revise ONLY Task.md.

Once Task.md reflects the agreed plan, STOP. Do not use plan mode, do not ask for
approval, and do not implement, ship, or open a PR. Task.md is the deliverable —
Codex (or Copilot) picks up from there. Stay strictly read-only on all
source/codebase files the entire session; the only file you may write is Task.md.

End with this ready-to-paste handoff:

```bash
codex "Implement Task.md at the repo root, step by step. After each step run the checks it lists. Don't edit Task.md."
```

Feature/ticket: $ARGUMENTS
