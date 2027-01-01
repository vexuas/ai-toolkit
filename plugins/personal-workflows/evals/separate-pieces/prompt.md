---
tags: [swarm-composer]
max_turns: 15
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

How should we split this between agents? It's one release and one PR with three pieces:

- Retries with a failure log in `mail-worker/`.
- A rewritten CSV parser in `importer/` that handles quotes and line breaks.
- A health endpoint in `stock-sync/`.

Each folder has its own tests, run with `npm test -w <folder>`. Each piece also needs a line in the shared `CHANGELOG.md`. We agreed yesterday that all three report failures as `{ code, retryable }`, because the status page reads that shape.

You can't see the repo from here, so go by what I've written.
