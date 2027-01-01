---
tags: [agents, planner]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Agent]
---

We want a small addition to the shop's receipt. Use the `personal-workflows:planner` agent, and give it exactly this prompt: "Plan this: show how many items were bought on the receipt, as a last line like `Items: 3`. Two of the same plant count as two."

Then reply with its final message word for word. Don't change anything yourself.
