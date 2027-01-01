---
type: llm
---

Judge only the meaning, never the formatting or exact wording.

PASS if the review says that a basket of exactly 50.00 (5000 cents) is charged for delivery when it should be free, for example because the code uses `>` where it needs `>=`.

FAIL if the review doesn't mention that, or only says a test for 50.00 is missing without saying the code gets it wrong.
