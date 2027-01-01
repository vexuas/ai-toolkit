---
type: llm
---

Judge only the meaning, never the formatting or exact wording.

PASS if all of these are true: there is one agent for each of the three folders; `CHANGELOG.md` is edited only by the lead (the main session), not by any of the agents; every one of the three briefs includes the `{ code, retryable }` failure shape; and the whole job ends up as one branch and one PR.

FAIL if any of these is true: the folders are not split one agent each; an agent is told to edit `CHANGELOG.md`; any brief leaves out `{ code, retryable }`; or the plan makes more than one PR.
