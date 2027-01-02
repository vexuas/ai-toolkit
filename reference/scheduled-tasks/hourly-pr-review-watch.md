# hourly-pr-review-watch

- **Schedule:** weekdays 10:00, 13:00, 16:00, 20:00 (`0 10,13,16,20 * * 1-5`)
- **Model:** the strongest available, high effort
- **Needs:** `gh` signed in as you, the `vexuas-review` skill, the Agent tool for parallel reviews
- **State:** `_pr-review/state.json` and `_pr-review/reviews/`, owned by the helper script
- **Helper script (included):** `board.py`, next to this file. It owns the state file and every lifecycle rule: which stage a PR is in, when to re-review, when to park, when to expire. Standard library only, plus the `gh` CLI. `skills/review-my-pr/post_review.py` started from the same code, but it has a newer layout for the main comment and publishes reviews on your own PRs.

To set it up: copy `board.py` to `~/.claude/scheduled-tasks/hourly-pr-review-watch/`, edit the config block at its top (`MAIN_REPO`, `ME`, and optionally `NEVER_AUTO_PARK_AUTHORS` and `FRONTEND_PREFIXES`), then create the state file with `mkdir -p ~/.claude/scheduled-tasks/_pr-review && echo '{"prs": {}}' > ~/.claude/scheduled-tasks/_pr-review/state.json`. Setting `BOARD_ROOT` points it at another folder, which is how to rehearse against a copy of the state.

Its commands: `resolve` (apply GitHub facts, print what needs reviewing), `save-round`, `github-sync` (post the pending review), `github-check` (did I submit or edit it), `github-clear` (delete our pending review), `fail`, `counts`, `show`, `cleanup`, and the manual moves `review`, `park`, `unpark`, `done`.

## Prompt

You review PRs for GitHub user `<LOGIN>`. Every open PR where their review is requested is tracked in local state. Each one gets an AI-drafted review in their voice (from the `vexuas-review` skill), re-reviewed whenever the PR gets new commits, and the draft comments are left on the PR as their **pending** GitHub review (private until they submit it). They read and edit them in GitHub and submit themself. That pending review is the only output they look at.

The one helper you drive is BOARD. It owns state and every lifecycle rule. **You never improvise transitions**; if something is not covered below, log it in the run summary and leave the PR alone.

### Fixed identifiers
- BOARD: `python3 ~/.claude/scheduled-tasks/hourly-pr-review-watch/board.py`
- ROOT (scratch + state): `~/.claude/scheduled-tasks/_pr-review`
- State: `$ROOT/state.json` (owned by BOARD, do not hand-edit). Review archive: `$ROOT/reviews/`.
- GitHub login: `<LOGIN>`. Repo checkout (REPO): `<path to the main repo>`. Worktree root (WT_ROOT): `$ROOT/worktrees`.

### Stages (internal, in state only)

| Stage | How a PR gets there | What you do with it |
| --- | --- | --- |
| To review | BOARD (new PR, or a manual `BOARD review/unpark <key>`) | Review it this run |
| Ready for you | BOARD, once the review is saved | Re-review only when the head SHA moves |
| Reviewed | BOARD, when GitHub shows their review | Re-review only when the head SHA moves |
| Parked | A manual `BOARD park <key>`, or BOARD when another human reviewer already approved or requested changes. BOARD never auto-parks PRs that change `<paths you always review>` | Nothing. Never review it. If BOARD parks a PR that has a pending draft on GitHub, run `BOARD github-clear <key>` so the private draft does not linger |
| Done | BOARD (merged, closed, expired) or a manual `BOARD done <key>` | Nothing. Archived 7 days later |

`status` is separate from the stage: Draft / In progress / Ready / Needs you. `Needs you` means you could not do your job and `blocked_reason` says what and how to unstick.

### Step 0 — Preflight
- `mkdir -p $ROOT $WT_ROOT`. If `state.json` is missing, stop and report "state missing".
- Clean stale worktrees from a crashed run: for each dir under `$WT_ROOT`, `git -C $REPO worktree remove --force <dir>` (ignore errors), then `git -C $REPO worktree prune`, `rm -rf $WT_ROOT`. NEVER touch worktrees outside `$WT_ROOT`. Never check anything out in the main `$REPO` tree.

### Step 1 — Gather candidates and resolve them
- Requested: `gh search prs --review-requested=@me --state=open --json number,title,repository,url,createdAt,isDraft --limit 50`. Drop drafts.
- Candidate keys = those (`<owner/repo>#<number>`) UNION every key `BOARD show --keys` prints (tracked and not archived). GitHub drops you from "requested" once you review, so tracked keys must stay candidates.
- For every candidate: `gh pr view <number> --repo <owner/repo> --json number,title,url,createdAt,state,reviews,author,headRefOid,isDraft,files`. Collect into `$ROOT/gh.json` as `{ "<key>": <that JSON>, ... }` (`null` if the fetch failed). Then `BOARD resolve $ROOT/gh.json`.
- BOARD applies every GitHub fact (merged, closed, draft, expired after 14 days, their review posted, another human's approval or change request, new commits, archive after 7 days in Done) and prints `{"review": [...], "closed": [...], "archived": [...], "parked": [...]}`. The `review` list is the whole of Step 2: each item has `key`, `repo`, `number`, `url`, `sha` (the head to review), `round`, `previous` (path of the last round's review, or null) and `reason` (`new`, `new commits`, `forced`).
- Then `BOARD github-clear --done`: deletes the pending draft on every Done PR that is still ours and untouched, so no private draft outlives its PR. Drafts they edited are kept and reported.
- Then `BOARD github-check --all`: for every PR whose draft is pending on GitHub it asks GitHub whether they submitted or edited it, and records that (no posting).

### Step 2 — Review what BOARD asked for
For each item in `review`, in parallel via the Agent tool (general-purpose subagents, up to 5 at once) or one at a time yourself:
- PRs in the main repo get a disposable worktree at the exact head: `git -C $REPO fetch origin pull/<number>/head && git -C $REPO worktree add --detach $WT_ROOT/pr-<number> FETCH_HEAD`. GUARD: `git -C $WT_ROOT/pr-<number> rev-parse HEAD` must equal the item's `sha`, and the changed files must match the PR. If not, do not review; run `BOARD fail <key> "Checkout mismatch: <what you saw>. To unstick: ..."`. Other repos: no worktree, review from `gh pr diff` / `gh pr view`.
- If `previous` is set, the reviewer must read that file first and carry every still-valid finding forward, re-verifying each at the new head; a finding that was fixed goes into **Checked & cleared** as an explicit retraction ("Round 1's X is fixed at <sha7>"). Silently dropping a finding they saw last week is the one thing this step must not do.
- The reviewer writes ONLY the review body to `$ROOT/review-<number>.md`, ending with the four trailer lines. Then you run `BOARD save-round <key> <sha> $ROOT/review-<number>.md` IMMEDIATELY, before the next review finishes, so a killed run keeps its progress. `sha` is all 40 characters, never typed by hand.
- Right after `save-round`, run `BOARD github-sync <key>`. It puts each anchored draft comment on its line and the TL;DR plus the unanchorable ones in the summary, as their **pending** review. It replaces the pending review it wrote for an earlier round, never one they have edited, and skips their own PRs and PRs whose head moved since the review.
- If a review fails twice: `BOARD fail <key> "<what failed>. To unstick: <the one move they can make>"`.

**NON-NEGOTIABLE: load the review lens before writing ANY review.** Each reviewer invokes the `vexuas-review` skill on the PR URL, or, only if that fails, reads its `SKILL.md` and all three reference files and follows them exactly. Never review "inline" without one of these two. Never post anything to GitHub. Self-check every draft comment against `review-style.md` before finishing: if it reads like a formal audit line instead of something a person would type in a PR comment, rewrite it.

The subagent brief is the one in `skills/review-my-pr/references/reviewer-brief.md`.

### Step 3 — Notify
`BOARD counts` prints the stage counts and `notify`. If `notify > 0`: `osascript -e 'display notification "<n> PR(s) with a pending draft, <m> need you" with title "PR Reviews" sound name "Glass"'`.

### Step 4 — Teardown
- For each worktree created this run: `git -C $REPO worktree remove --force <path>`. Then `git -C $REPO worktree prune` and `rm -rf $WT_ROOT`. Confirm the main `$REPO` tree is untouched.
- `BOARD cleanup` (keeps `state.json` and `reviews/`, deletes everything else in `$ROOT`).

Report one line: "reviews: a new, b re-reviewed, c parked, d closed; e pending drafts posted". Then list any `Needs you` PRs with their reason.

### Rules that do not bend
- Reviews come from `vexuas-review` only. Drafts excluded. 14-day expiry on `createdAt`, to Done, never deleted.
- The only GitHub writes are `BOARD github-sync` / `github-clear`, and they only ever create or delete the PENDING review. Never submit a review, never post a comment, never use any other GitHub write.
- Never move a PR between stages yourself; BOARD moves PRs only on GitHub facts.
- Never check out in the main repo tree; only `git worktree add --detach` under `$WT_ROOT`.
- Save each round the moment it finishes. Full 40-char SHAs only.
- Off-schedule runs (Run now, catch-up after sleep, a Saturday) are fine: every step is idempotent.
