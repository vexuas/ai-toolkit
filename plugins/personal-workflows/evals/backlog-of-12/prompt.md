---
tags: [swarm-composer]
max_turns: 15
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Here's my backlog for Fernly, our plant shop app. How should we split it between agents?

- FERN-101: The CSV import in `importer/` drops rows with quoted commas. Rewrite the parser to handle quotes and line breaks.
- FERN-102: Reminder emails in `reminders/` go out in UTC. Use each customer's own timezone, including clock changes.
- FERN-103: The sync in `stock-sync/` gives up on the first failure. Add retries and a failure log.
- FERN-104: The resizer in `images/` loses transparency and rotates phone photos wrong. Fix both and add tests.
- FERN-105: The command line tool in `export-cli/` has no tests. Cover all nine commands.
- FERN-106: Show tax per line on invoices, in `invoices/template.ts`.
- FERN-107: Add the customer's company address to invoices, in `invoices/template.ts`.
- FERN-108: Fix totals on invoices longer than a page, in `invoices/template.ts`.
- FERN-109: Make checkout feel nicer.
- FERN-110: Search is bad.
- FERN-111: Sort out the dashboard thing from last week.
- FERN-112: Plant subscriptions: pick a plan, get charged monthly, have orders created from it, and pause it from the account page. There's no data model yet.

The folders for 101 to 105 are separate and each has its own tests, run with `npm test -w <folder>`. So does `invoices/`.

You can't see the repo from here, so go by what I've written.
