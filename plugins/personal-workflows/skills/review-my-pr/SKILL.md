---
name: review-my-pr
description: >
  Run the vexuas-review lens on a PR in a fresh subagent and post the result as a GitHub review.
  It publishes the review on vexuas's own PRs and leaves a PENDING one on anyone else's. Use when
  vexuas says "review my PR", "run the PR reviewer on this", "/review-my-pr", "leave a pending
  review on Sam's PR", or wants a Claude review on GitHub. Other review requests that don't
  mention GitHub go to vexuas-review. Never submits a review on someone else's PR and never
  posts a plain comment.
---

# Review a PR on GitHub

Runs the reviewer on a PR, once, and posts the result as a review from his account:
- **His own PR:** published straight away as a comment review, so there's nothing to submit.
- **Someone else's PR:** left **pending** (only he sees it until he submits it).

**Input:** a PR URL or number. No input: the current branch's PR (`gh pr view --json url`).
Drafts are fine.

Set `REVIEW_ROOT` to a new folder in the scratchpad (for example `<scratchpad>/review-my-pr`).
Set `REPO_ROOT` to the PR's local checkout (`git rev-parse --show-toplevel`).

## 1. Checkout at the PR head
- `gh pr view <n> --repo <repo> --json headRefOid,title,files,author,isCrossRepository`.
- It's his own PR only if `author.login` matches `gh api user --jq .login`. If you can't tell,
  treat it as someone else's.
- Use an existing worktree already at that SHA (`git worktree list`, then
  `git -C <path> rev-parse HEAD`), as long as it has no uncommitted changes to the PR's files.
- Otherwise `git -C $REPO_ROOT fetch origin pull/<n>/head` and
  `git -C $REPO_ROOT worktree add --detach $REVIEW_ROOT/pr-<n> FETCH_HEAD`.
  For a repo with no local checkout, skip the worktree and review from `gh pr diff`.
- HEAD must equal `headRefOid` and the changed files must match `gh pr diff --name-only`.
  If not, stop and say what you saw.

## 2. Review
**Already have a review he's read in this chat?** When he asks to post it, don't start a new one:
- Write those findings to the out file below, in the format from the brief. Keep his edits, leave
  out what he dropped, and add nothing new.
- If the PR's head moved since that review, tell him and ask before going on.
- Then go straight to step 4. If a finding looks wrong by now, ask him instead of changing it.

Otherwise:

Start ONE fresh general-purpose subagent with the brief in
`${CLAUDE_SKILL_DIR}/references/reviewer-brief.md`, word for word, placeholders
filled in:
- Out file: `$REVIEW_ROOT/reviews/<owner>-<repo>-<n>/<sha7>.md`.
- Code root: the worktree from step 1.
- vexuas-review folder: `${CLAUDE_SKILL_DIR}/../vexuas-review`.
- No previous round.
- Whose PR: "vexuas's own" or "someone else's", from step 1.

Add to the brief:
- It must not edit, commit, stash or check out anything in the code root.
- It must skip vexuas-review's "offer to post" step.
- It may run the relevant unit tests, but never run anything against an outside service or a
  database.
- On someone else's PR from a fork (`isCrossRepository` is true), it must not run tests or any
  other code from the checkout, since that runs a stranger's code on this laptop. This replaces
  the line about unit tests.

Brief it fresh, without your own opinion of the code. Keep the brief's file format exactly,
because step 4 parses it.

## 3. Check the findings yourself
For every finding, read the code it points at and confirm the claim, including any
"no other place does X" claim (grep for it).

Drop anything that doesn't hold:
- remove its table row and its detail block
- add a "Checked & cleared" bullet saying why
- keep the numbers in the table and the detail blocks matching
- fix the `findings:` and `blockers:` trailer lines
- check the verdict still fits: no approval with a 🚫 finding left, and no "Needs changes" or
  "Blocked" with no findings left
- if none are left, replace the table and detail section with the line `**Findings:** none.`
- if the main comment, TL;DR, `verdict:` or `tldr:` relied on it, fix those too

Tell vexuas what you dropped and why.

## 4. Post it
```bash
python3 "${CLAUDE_SKILL_DIR}/post_review.py" \
  --repo <owner/repo> --number <n> --sha <40-char headRefOid> \
  --file $REVIEW_ROOT/reviews/<owner>-<repo>-<n>/<sha7>.md --dry-run
```
- Run it with `--dry-run` first. Check that:
  - `format` matches whose PR it is, and `on_post` says `publish` only on his own
  - every finding anchored (`unanchored` empty)
  - `body` and `comments` read right. If they don't, fix the review file and run the dry run again.
- If a finding didn't anchor, it goes into the main comment. That's fine, but mention it.
- Only run it without `--dry-run` once the findings are checked and `body` and `comments` are
  read, since a published review can't be quietly undone.
- If the script refuses the review file, its message says what's missing. Fix the file and dry
  run again.
- It also refuses in three cases about the PR itself:
  - **The PR head moved:** start again from step 1.
  - **vexuas already has a pending review on the PR:** stop and tell him. GitHub allows only
    one pending review per person per PR. Never delete his.
  - **vexuas already submitted a review on this exact commit:** stop and tell him. Pass
    `--force` only if he asks for another round on the same commit.
- Never run it without `--dry-run` just to test it: every run without that flag posts.
- Confirm on GitHub: `gh api repos/<repo>/pulls/<n>/reviews/<id>` should show state
  `COMMENTED` on his own PR or `PENDING` on someone else's, under his login. The inline comments
  are at `.../reviews/<id>/comments`.

## 5. Teardown
- Remove a worktree you created: `git -C $REPO_ROOT worktree remove --force <path>`.
- Leave his own worktrees alone.
- Keep the review file. Give its full path.

## Report
- the verdict and the main comment
- whether it was published or left pending
- each posted comment: its severity, its `file:line`, and one line on what it says
- what you dropped and why
- the review file's path
- on his own PR only, the offer to fix the findings

## Rules
- The only GitHub write is the one review.
- His own PR: it's published, with `event: COMMENT`.
- Someone else's PR: it stays pending. No `event` field, never submitted.
- Never post a plain comment or change the PR's draft state.
- The reviewer uses the vexuas-review lens only.
