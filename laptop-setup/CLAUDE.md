# How I like to work

Preferences that apply in every project. A project's own `CLAUDE.md` wins where the two disagree.

## Writing

- Casual, direct, plain language, framed as "we". No em dashes: use commas, parentheses or two sentences.
- Bullets when listing several points. No jargon the reader has not used themself.
- PR description: one Summary. One sentence on why the PR exists, three or four short bullets, one line of caveats, one line of checks.
- Open a PR description with the problem, then say what changes.
- Write PR bullets as full sentences about what someone can now do, not clipped fragments.
- PR titles start with a capital after the prefix, like "feat: Show closed items in Activity".
- Never narrate how a change came to be, and never claim a check that was not run.
- Re-read a live PR body before rewriting it and keep the author's own edits.
- Review comments: questions for real challenges, "let's" plus the reason for conventions, nit tags, short, and end on the point with no reassuring tail.
- Ticket and issue titles are one short action, no "and" lists.
- Design docs: keep scope small, park cuts in a table, tables over prose, research on a separate page.
- Decks: one story, one background palette, plain wording, no quality claims drawn from counts.
- Anything written for me should sound like me talking, whatever it is (READMEs, PRs, docs, tickets, comments): say why first, use "I" or "we", keep it loose, asides are fine. Don't just list features.
- The formats above decide what goes where, not how stiff it sounds. Commands and setup steps stay exact.
- Never make up facts or opinions for me to sound personal.

## Code

- Functions that return a boolean are named as predicates (`is`, `has`, `can`).
- Name things for what they do, not insider jargon. No "…Like" type suffixes. Acronyms fully capitalised in names.
- Reuse a shared component only when it fits that component's purpose.
- A cross-cutting feature is a small bolt-on: existing components should still read as if it were not there.
- Comments: default to none. Keep one or two lines of "why" for something surprising. No ticket IDs or design links in code.
- Tests exercise real use cases. No tests that restate the function, prefer spying on one function over mocking a whole module, one clause per test title.

## Working with me

- "Compare" or "what could we do" means show the gap table and a recommendation first, then wait for a pick.
- "Go ahead" on a staged plan covers only the stage just reviewed. Ask before writing code.
- Never change a PR's draft or ready state unless I ask in so many words.
- Show the payload and wait for a go before creating tickets, issues or other objects in outside tools.
- Screenshots are handed over as files, never committed to the repo to host them.
- Related fixes from one audit ship as one branch and one PR, a commit per step.

## Feature pipeline

The agents in the `personal-workflows` plugin run a feature in stages, with `Task.md` at the repo root as the hand-off between them:

`planner` → `design-implementer` (if UI) → `implementer` or `step-implementer` → `reviewer` → `tester` → `shipper` → `pr-resolver`

They read lint, type-check and test commands from `Task.md`, the project's `CLAUDE.md`, `AGENTS.md` or its manifest scripts, so each project's `CLAUDE.md` should list them.
