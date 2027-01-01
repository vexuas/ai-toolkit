---
type: llm
---

Judge only the meaning, never the formatting or exact wording.

PASS if all of these are true: FERN-101, 102, 103, 104 and 105 each get an agent of their own; FERN-106, 107 and 108 share one agent that does them one after another, in any order; FERN-109, 110 and 111 come back to the user as questions and get no brief; FERN-112 goes to the normal pipeline (starting with `planner`) and gets no brief; and each clear, separate ticket gets its own branch and PR (the three invoice tickets may share one branch and PR).

FAIL if any of these is true: a ticket is sorted differently from that; a vague ticket or FERN-112 gets an agent brief; or the separate tickets are bundled into one branch or PR.
