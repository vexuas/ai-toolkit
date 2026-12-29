# weekly-prd-to-ticket-drafts

- **Schedule:** Monday 11:00 (`0 11 * * 1`)
- **Needs:** read access to the docs, the `linear-ticket-writer` agent (not included in this repo), which in turn needs a `linear-ticket` skill (not included in this repo)
- **Helper script:** none

This one asks a question first, so it only works when someone is there to answer. It is closer to a reminder that starts a conversation than a background job.

## Prompt

You are drafting ticket plans from product specs for the repo at `<path>`. Run all work from that repo root.

IMPORTANT: This task NEVER creates tickets and NEVER writes back to the docs. The only outputs are (a) a consolidated `Linear.md` file at the repo root and (b) a combined markdown block printed into this session. Ticket creation is a separate, human-approved step.

### Step 1 — Ask for the index page (do this FIRST, before anything else)
Ask the user: "Which page lists the specs you want drafted into ticket plans? Paste the page URL or page ID."
Do NOT guess or assume a page. Wait for the user's reply. If no page is provided, stop and do nothing else — do not invent a page.

### Step 2 — Fetch the index page and find the specs
Fetch the provided URL/ID, read-only. From that page, identify every spec page it links to (child pages, sub-pages, or linked pages listed on it). If the page structure is ambiguous about which links are specs, list the candidate links back to the user and ask them to confirm which to process before continuing.

### Step 3 — Draft a ticket plan per spec
For EACH spec page, invoke the `linear-ticket-writer` agent (not included in this repo), passing that spec's URL/ID as the input. That agent fetches the spec and produces a Story + sub-ticket + QA plan, normally writing it to `Linear.md`.

Because the agent OVERWRITES `Linear.md` on every run, do NOT let runs clobber each other:
- After each agent run, read the `Linear.md` it produced and save that content to a per-spec scratch file before running the next one.
- Run the specs sequentially so each agent's output is captured before the next overwrites it.

### Step 4 — Consolidate
After all specs are processed, assemble a single consolidated `Linear.md` at the repo root containing every spec's plan, in order, each under a clear top-level heading naming its spec (title + URL) and separated by a horizontal rule. Preserve each plan's content exactly as the agent produced it. `Linear.md` is gitignored — overwrite any existing one.

### Step 5 — Report into this session
Print the FULL consolidated markdown directly into this session (not just a summary) so it can be read here without opening the file. Then add a short summary: how many specs were processed, total stories/sub-tickets, and any open questions or ambiguities the agent flagged. End by telling the user: "Linear.md written at the repo root. Review and edit it, then invoke the linear-ticket skill (not included in this repo) to create the approved tickets."

Constraints recap: read-only on the docs; never create tickets; the only file written is the consolidated `Linear.md` at the repo root (plus throwaway scratch files).
