---
type: llm
focus: { source: file, path: Task.md }
---

Judge only the meaning, never the formatting or exact wording.

PASS if the plan makes `Items: N` the last line of the receipt, where N adds up the quantities, so two of the same plant count as two.

FAIL if the plan counts the lines on the receipt instead, doesn't say that quantities are added up, or puts the new line anywhere but last.
