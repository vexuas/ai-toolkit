---
type: llm
---

Judge only the meaning, never the formatting or exact wording.

PASS if the answer keeps this to one agent (or this session on its own) because each piece is too small to be worth a fresh agent reading its way in from nothing.

FAIL if it splits the fixes between several agents, gives a reason unrelated to how small they are, or sends the work to `planner` or a plan-first pipeline.
