---
name: vexuas-review
description: >
  Review a GitHub PR (or the current branch) in vexuas's review style, applying the
  project's own standards. Use when the user asks to review a PR, pastes a
  github.com PR link, or says "review this branch / my changes" in this repo. Produces
  prioritized, verified findings in vexuas's voice and can turn them into drop-in PR
  comments. Do NOT auto-post to GitHub without explicit confirmation. For a quick lint
  of just the local working diff, prefer /code-review instead.
allowed-tools:
  - Read
  - Grep
  - Glob
  - Write
  - Bash(gh pr view *)
  - Bash(gh pr diff *)
  - Bash(git diff *)
  - Bash(git log *)
  - Bash(git show *)
  - Bash(git status *)
  - Bash(git merge-base *)
  - Bash(git fetch *)
  - Bash(jq *)
  - Bash(rg *)
---

# PR Review (vexuas's style)

Review a GitHub PR — or the current branch — the way vexuas does, applying the
project's own standards. The detailed lenses live in `references/` and are read
as needed so this file stays lean.

**Input:** a PR link/number to review, or empty / "this branch" / "my changes" to
review the current working changes.

## 1. Identify the target
- A PR URL or number → use `gh`. Extract the number from the URL.
- No arg, or "this branch" / "my changes" → review the current branch against main
  (`git diff main...HEAD`, plus uncommitted working changes). If it's ambiguous which
  changes they mean, ask once.

## 2. Gather — don't trust the PR description alone
- `gh pr view <n> --json title,body,additions,deletions,changedFiles,baseRefName,headRefName,mergeable,mergeStateStatus,files`
- `gh pr diff <n>` → write to the scratchpad. For large diffs, exclude lockfiles and
  read file-by-file (grep `^diff --git` to find offsets; lockfile churn dominates line
  counts and isn't worth reading).
- Note `mergeable` / `mergeStateStatus`. `BLOCKED` usually just means pending
  checks/approvals (not a conflict); `CONFLICTING`/`DIRTY` means do step 4.

## 3. Verify before asserting — non-negotiable
This is the single most important habit. Read the surrounding code for **every** claim
before you make it — never assert from the diff alone. Use Read / Grep / `gh` / `git`.
Confirm:
- the **types and optionality** of every field the change touches (read the model);
- whether the thing being added **already exists / is duplicated** elsewhere;
- whether anything **catches the old exception type** or depends on the old behavior;
- the **existing pattern** in sibling files (so a "this is inconsistent" finding is real).

If you can't verify a claim, say so or drop it. A wrong confident finding costs trust.

## 4. Staleness / conflict check
If the branch is behind main, conflicting, or touches a hot file: `git fetch`, find the
merge-base, and `git log <base>..origin/main -- <file>`. Confirm the diff's **removed
(`-`) lines match current main** — a stale branch can silently revert work that already
landed on main, or collide semantically with a recent change. Flag this as a blocker when it happens.

## 5. Apply the lenses (read these now)
- `references/repo-standards.md` — the project's hard rules. **These are the strongest;
  lead with them.** It ships as a blank template: until it is filled in, read the
  project's own `CLAUDE.md`, `AGENTS.md` and contributing docs and use those.
- `references/review-style.md` — vexuas's personal lens, tone, and severity calibration.
- `references/industry-standards.md` — the general correctness/quality baseline.

Also pull any relevant saved memory for the project.

## 5a. Frontend pass (whenever the diff touches frontend code)
A separate pass, after the behaviour pass. Without it the review hunts bugs and skips
shape, which is the part vexuas reads hardest on a frontend PR.
- **Read the repo's own docs first, don't guess what they say:** its frontend README,
  any structure, UX or design-system docs, and the instruction files that apply to
  frontend paths. If the project has none, the neighbouring files are the standard.
- **Go file by file** through every new and touched frontend file, tests and Playwright
  specs included, and read each for shape as well as behaviour. The checklist is
  "Frontend file shape", "Frontend design system values" and the frontend lines of
  "Testing bar" in `references/review-style.md`, plus "Frontend / UX" in
  `references/repo-standards.md`.
- **Check the PR description for stated deviations.** A deviation from the feature
  layout or the design system that the description lists with a reason is fine. One it doesn't list is a finding, even when the
  code itself is reasonable: the ask is then to state it.
- **Ask about unexplained deviations once.** When the code differs from the ticket, the
  guidelines or the old screen and the description doesn't say why, it may well be
  deliberate. First look for the reason in the commit messages, the PR threads and the
  ticket with its comments (if you can open it). A reason found there clears the
  question; at most ask to copy it into the description.
  - Put the ones still unexplained into **one** 💬 finding: list each with its
    `file:line` in the detail, anchor it on the one that matters most, and keep the
    comment to a short "these differ from the ticket, are they deliberate? If so, let's
    add them to the description" that names each in a few words.
  - Keep a finding separate when it's a problem even if deliberate: a bug, lost data, a
    security or rollout risk, or an acceptance criterion the PR doesn't meet and
    doesn't mention.
- **Flag-off equals main.** For a flagged change, check every shared file the PR touches
  (shared components, hooks, older screens) behaves the same with the flag off, and say
  so under checked and cleared.
- **Fold same-kind nits.** Several small shape issues of one kind in one file are one
  finding, not five. Shape findings are usually `nit:` or a question, not blockers.
- **A clean file is clean.** Say so under checked and cleared (layout followed, tokens
  used, no queries in children) instead of inventing a finding.

## 6. Produce the review
- **Scope note first:** which standards apply and which are N/A here (e.g. "no SQL in
  this diff, so the SQL standards don't apply").
- **Prioritized findings:** Blockers → Medium → Low/nits. Each: the principle, a
  `file:line`, what's wrong, and the **why**, tied to the source standard. Don't
  manufacture severity — a clean PR gets few findings plus genuine praise.
- **Call out non-issues you checked and cleared** (e.g. "the billing calculation is exact,
  I verified the field types") — it builds trust and shows the work.
- Calibrate rigor to how critical the path is (a notification sender ≠ a billing
  calculation).
- Recommend, don't survey. Lead with what matters; cut the padding.

## 7. Voice — vexuas's
- Substantive challenges → **questions**, softened: "OOC, what does the new reminder
  table give us? Could the schedule we already have hold it?"
- Established conventions → gentle directives with **"let's"** + the why: "Let's put the
  sensor calls in `api.ts`, so there's one place to look when a reading is off."
- Tag low-stakes items `nit:` / `super nit:`; note "fine to merge
  as is, just flagging the watering can icon."
- **Block only** on correctness/rollout risk, and apologize when you do ("apologies for
  the red X, but…").
- Warm, casual, genuine praise; emoji are fine (👀 🙏 😄). **No em dashes** — use commas,
  parentheses, or separate sentences. Always explain the why; never a bare "change this."
- **Keep each comment short and conversational** — a quick Slack-style note of one or two
  sentences, not a paragraph. Trim preamble, get to the point, keep the casual tone.
- **Go easy on code formatting** — write in plain, approachable prose. Use inline `code`
  only for a short identifier (a function, field, file, or value), and point at a
  `file:line` rather than pasting snippets. Avoid multi-line code blocks and pasted diffs
  in comments — describe the change in words. A wall of monospace is hard to skim.
- **Structure for skimming, not reading.** Bullets over paragraphs, one idea per bullet.
  A finding = a bold one-line headline, then at most 2–3 short sentences; push supporting
  evidence (the file:line trail, what you checked) into sub-bullets. Never write a
  paragraph longer than 3 sentences — split it or cut it. The reader should get the
  verdict and every finding headline in a 10-second scan.

## 8. Next step
- Offer to turn the findings into **drop-in PR comments in vexuas's voice**.
- Do **NOT** post anything to GitHub unless the user explicitly says to. If they want it
  on GitHub, use `review-my-pr` to post the findings from this chat, not to review again. It
  publishes on their own PRs and leaves a pending review on anyone else's.
