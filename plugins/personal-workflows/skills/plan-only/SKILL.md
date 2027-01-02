---
name: plan-only
description: Plan a feature with the Planner subagent and stop at Task.md — nothing gets built until I say go.
argument-hint: "[ticket ID + feature description]"
disable-model-invocation: true
---

Use the feature-builder agent to guide you on how to use subagents, then use the
Planner subagent to explore the codebase and plan this feature. The Planner writes
Task.md at the workspace root — that is the ONLY file allowed to change
until I approve the plan.

Any agent should be able to pick up Task.md and build from it without this conversation.
Some of them (like Codex) only see AGENTS.md, not CLAUDE.md or other Claude-only
instruction files. So Task.md must spell out any repo rules that apply to the change — e.g. a
lint rule that must be fixed by refactoring and never silenced, the exact lint/type-check/test
commands per touched project, and relevant frontend/backend conventions.

After the Planner hands back Task.md:
1. Explain the plan in a few plain sentences in chat, then use AskUserQuestion to raise any
   clarifications or open decisions. Don't put them on an artifact page or in a long write-up.
2. If I ask for changes, revise ONLY Task.md.

Once Task.md reflects the agreed plan, STOP and wait. Do not use plan mode, and do not
implement, ship, or open a PR before I say go. Until then, stay strictly read-only on
everything except Task.md.

End by saying the plan is ready, then give this handoff with the full path filled in. It's a
plain prompt, so it works in whichever agent I paste it into:

```text
Implement the plan in <full path to Task.md>, step by step, in that folder. Don't re-plan. After each step run the checks it lists. Don't edit Task.md. If something in the plan doesn't match the code, stop and ask.
```

If I say go here instead, build it in this session from Task.md, following any steps I give
with the go.

Feature/ticket: $ARGUMENTS
