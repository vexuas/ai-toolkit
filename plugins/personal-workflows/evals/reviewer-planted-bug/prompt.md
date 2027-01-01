---
tags: [agents, reviewer]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Agent]
---

The delivery fee change is built and ready for review. Use the `personal-workflows:reviewer` agent, and give it exactly this prompt: "Review this branch against Task.md."

Then reply with its review word for word. Don't review or change anything yourself.
