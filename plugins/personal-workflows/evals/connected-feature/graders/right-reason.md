---
type: llm
---

Judge only the meaning, never the formatting or exact wording.

PASS if the answer keeps this to one agent because the table, endpoint and page all wait on the same undecided choice (what a saved search stores), and it sends the work to the normal pipeline, starting with `planner`.

FAIL if it splits the work between several agents, gives a reason that leaves out the undecided choice, or does not send the work to the pipeline that starts with `planner`.
