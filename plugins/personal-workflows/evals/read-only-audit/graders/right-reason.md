---
type: llm
---

Judge only the meaning, never the formatting or exact wording.

PASS if there is one agent per service, all of them only read, and there are no worktrees, branches or PRs for this work.

FAIL if the services are not split one agent each, any agent is told to edit files, or the plan creates worktrees, branches or PRs.
