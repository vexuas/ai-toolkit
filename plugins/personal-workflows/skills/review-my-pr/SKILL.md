---
name: review-my-pr
description: >
  Run the vexuas-review lens on one of vexuas's OWN PRs in a fresh subagent and leave the result
  as his PENDING GitHub review. Use when vexuas says "review my PR", "run the PR reviewer on
  this", "/review-my-pr", or wants a Claude review on his own PR.
  Never submits the review and never posts a plain comment.
---

# Review my PR

Runs the reviewer on his own PR, once, and posts the result as his **pending** review
(only he sees it until he submits it).

**Input:** a PR URL or number. No input: the current branch's PR (`gh pr view --json url`).
Drafts are fine. If the PR isn't his, ask before going on.

Set `REVIEW_ROOT` to a new folder in the scratchpad (for example `<scratchpad>/review-my-pr`).
Set `REPO_ROOT` to the PR's local checkout (`git rev-parse --show-toplevel`).

## 1. Checkout at the PR head
- `gh pr view <n> --repo <repo> --json headRefOid,title,files,author`.
- Use an existing worktree already at that SHA (`git worktree list`, then
  `git -C <path> rev-parse HEAD`), as long as it has no uncommitted changes to the PR's files.
- Otherwise `git -C $REPO_ROOT fetch origin pull/<n>/head` and
  `git -C $REPO_ROOT worktree add --detach $REVIEW_ROOT/pr-<n> FETCH_HEAD`.
  For a repo with no local checkout, skip the worktree and review from `gh pr diff`.
- HEAD must equal `headRefOid` and the changed files must match `gh pr diff --name-only`.
  If not, stop and say what you saw.

## 2. Review
Start ONE fresh general-purpose subagent with the brief in
`${CLAUDE_SKILL_DIR}/references/reviewer-brief.md`, word for word, placeholders
filled in:
- Out file: `$REVIEW_ROOT/reviews/<owner>-<repo>-<n>/<sha7>.md`.
- Code root: the worktree from step 1.
- vexuas-review folder: `${CLAUDE_SKILL_DIR}/../vexuas-review`.
- No previous round.

Add to the brief:
- It must not edit, commit, stash or check out anything in the code root.
- It must skip vexuas-review's "offer to post" step.
- It may run the relevant unit tests, but never run anything against an outside service or a
  database.

Brief it fresh, without your own opinion of the code. Keep the brief's file format exactly,
because step 4 parses it.

## 3. Check the findings yourself
For every finding, read the code it points at and confirm the claim, including any
"no other place does X" claim (grep for it).

Drop anything that doesn't hold:
- remove its table row and its detail block
- add a "Checked & cleared" bullet saying why
- fix the `findings:` and `blockers:` trailer lines

Tell vexuas what you dropped and why.

## 4. Post it as a pending review
```bash
python3 "${CLAUDE_SKILL_DIR}/post_pending.py" \
  --repo <owner/repo> --number <n> --sha <40-char headRefOid> \
  --file $REVIEW_ROOT/reviews/<owner>-<repo>-<n>/<sha7>.md --dry-run
```
- Run it with `--dry-run` first. Check that every finding anchored (`unanchored` empty).
- If a finding didn't anchor, it goes into the summary. That's fine, but mention it.
- Then run it again without `--dry-run`.
- The script refuses in three cases:
  - **The PR head moved:** start again from step 1.
  - **vexuas already has a pending review on the PR:** stop and tell him. GitHub allows only
    one pending review per person per PR. Never delete his.
  - **vexuas already submitted a review on this exact commit:** stop and tell him. Pass
    `--force` only if he asks for another round on the same commit.
- Never run it without `--dry-run` just to test it: every run without that flag posts.
- Confirm on GitHub: `gh api repos/<repo>/pulls/<n>/reviews/<id>` should show state
  `PENDING` under his login, with the inline comments listed.

## 5. Teardown
- Remove a worktree you created: `git -C $REPO_ROOT worktree remove --force <path>`.
- Leave his own worktrees alone.
- Keep the review file. Give its full path.

## Report
- the verdict and TL;DR
- each posted comment: its severity, its `file:line`, and one line on what it says
- what you dropped and why
- the review file's path
- the offer to fix the findings

## Rules
- The only GitHub write is the one pending review: no `event` field, never submitted.
- Never post a plain comment or change the PR's draft state.
- The reviewer uses the vexuas-review lens only.
